import queue
import unittest
from unittest import mock

from eboard.chessnut.protocol import Protocol
from eboard.chessnut.parser import BoardType
from eboard.chessnut import usb_transport


class TestChessnutUsbTransport(unittest.TestCase):
    def test_search_board_filters_vendor_and_supported_product_families(self):
        devices = [
            {"vendor_id": 0x1234, "product_id": 0x8001, "path": b"wrong-vendor"},
            {"vendor_id": 0x2D80, "product_id": 0x8401, "path": b"unsupported"},
            {"vendor_id": 0x2D80, "product_id": 0x8501, "usage_page": 0xFF01, "path": b"wrong-page"},
            {"vendor_id": 0x2D80, "product_id": 0x8501, "path": b"chessnut-go"},
        ]
        with mock.patch.object(usb_transport, "hid") as hid:
            transport = usb_transport.UsbTransport(queue.Queue())
            hid.enumerate.return_value = devices
            self.assertEqual(transport.search_board(), b"chessnut-go")

    def test_write_sends_hid_report_with_its_report_id(self):
        transport = usb_transport.UsbTransport(queue.Queue())
        transport.usb_dev = mock.Mock()
        command = b"\x21\x01\x00"

        self.assertTrue(transport.write_mt(command))

        transport.usb_dev.write.assert_called_once_with(command)

    def test_usb_connection_is_tried_before_bluetooth(self):
        protocol = Protocol.__new__(Protocol)
        protocol.trque = queue.Queue()
        protocol.trans = None
        protocol.connected = False
        protocol.brd_type = None

        with mock.patch("eboard.chessnut.protocol.UsbTransport") as transport_class:
            transport = transport_class.return_value
            transport.is_init.return_value = True
            transport.search_board.return_value = b"chessnut-usb"
            transport.open_mt.return_value = True

            self.assertTrue(protocol._connect_usb())

        self.assertIs(protocol.trans, transport)
        self.assertTrue(protocol.connected)
        self.assertEqual(protocol.brd_type, BoardType.CHESSNUT_REGULAR)
        transport.open_mt.assert_called_once_with(b"chessnut-usb")

    def test_failed_usb_open_leaves_bluetooth_fallback_available(self):
        protocol = Protocol.__new__(Protocol)
        protocol.trque = queue.Queue()
        protocol.trans = None
        protocol.connected = False

        with mock.patch("eboard.chessnut.protocol.UsbTransport") as transport_class:
            transport = transport_class.return_value
            transport.is_init.return_value = True
            transport.search_board.return_value = b"chessnut-usb"
            transport.open_mt.return_value = False

            self.assertFalse(protocol._connect_usb())

        transport.quit.assert_called_once_with()
        self.assertIsNone(protocol.trans)
        self.assertFalse(protocol.connected)

    def test_missing_usb_board_leaves_bluetooth_fallback_available(self):
        protocol = Protocol.__new__(Protocol)
        protocol.trque = queue.Queue()
        protocol.trans = None
        protocol.connected = False

        with mock.patch("eboard.chessnut.protocol.UsbTransport") as transport_class:
            transport_class.return_value.is_init.return_value = True
            transport_class.return_value.search_board.return_value = None
            self.assertFalse(protocol._connect_usb())

        self.assertIsNone(protocol.trans)
        self.assertFalse(protocol.connected)


if __name__ == "__main__":
    unittest.main()
