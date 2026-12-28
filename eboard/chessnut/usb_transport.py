# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

import logging
import threading

try:
    import hid  # type: ignore
except ImportError:
    hid = None

logger = logging.getLogger(__name__)

VENDOR_ID = 0x2D80
PRODUCT_ID_FAMILIES = {0x80, 0x81, 0x82, 0x83, 0x85}
READ_REPORT_SIZE = 65
READ_TIMEOUT_MS = 200


class UsbTransport:
    """HID transport for Chessnut boards."""

    def __init__(self, que):
        self.que = que
        self.init = hid is not None
        self.usb_dev = None
        self.device_path = None
        self.thread_active = False
        self.event_thread = None

    def is_init(self):
        return self.init

    def search_board(self):
        if not self.init:
            return None

        try:
            devices = hid.enumerate(VENDOR_ID, 0)
        except OSError as exc:
            logger.warning("Chessnut USB discovery failed: %s", exc)
            return None

        for device in devices:
            product_id = device.get("product_id")
            family = product_id >> 8 if product_id is not None else None
            if device.get("vendor_id") == VENDOR_ID and (
                family in PRODUCT_ID_FAMILIES or product_id in PRODUCT_ID_FAMILIES
            ):
                self.device_path = device.get("path")
                if self.device_path is not None:
                    logger.info("Found Chessnut board at USB path %s", self.device_path)
                    return self.device_path
        return None

    def open_mt(self, device_path):
        try:
            self.usb_dev = hid.device()
            self.usb_dev.open_path(device_path)
        except OSError as exc:
            logger.warning("Could not open Chessnut USB device: %s", exc)
            self.usb_dev = None
            return False

        self.device_path = device_path
        self.thread_active = True
        self.event_thread = threading.Thread(target=self.event_worker_thread, daemon=True)
        self.event_thread.start()
        return True

    def write_mt(self, msg):
        if self.usb_dev is None:
            return False
        try:
            self.usb_dev.write(msg)
            return True
        except OSError as exc:
            logger.error("Chessnut USB write failed: %s", exc)
            return False

    def quit(self):
        self.thread_active = False

    def event_worker_thread(self):
        self.que.put("agent-state: online Connected to e-board via USB")
        try:
            while self.thread_active:
                report = self.usb_dev.read(READ_REPORT_SIZE, timeout_ms=READ_TIMEOUT_MS)
                if report:
                    self.que.put(bytearray(report))
        except OSError as exc:
            if self.thread_active:
                logger.warning("Chessnut USB connection lost: %s", exc)
                self.que.put("agent-state: offline USB connection lost")
        finally:
            self.thread_active = False
            if self.usb_dev is not None:
                try:
                    self.usb_dev.close()
                except OSError as exc:
                    logger.warning("Failed to close Chessnut USB device: %s", exc)
                self.usb_dev = None
