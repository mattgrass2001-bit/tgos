"""What usbmuxd does with an iPhone, for a card reader of QEMU's (VM case KI-320): it hears of the device through libusb, chooses its configuration, takes it for itself, once, and keeps it.
Bazzite's rule for iPhones (39-usbmuxd.rules) sets the device to no configuration whenever udev says that it came; the case has the same rule for the card reader.

usage: python3 -I usb-phone.py"""
import ctypes
from ctypes import POINTER, byref, c_int, c_long, c_uint, c_void_p

CAME, LEFT, ENUMERATE, ANY = 1, 2, 1, -1
usb = ctypes.CDLL("libusb-1.0.so.0")
usb.libusb_open.argtypes, usb.libusb_ref_device.argtypes, usb.libusb_unref_device.argtypes = [c_void_p, POINTER(c_void_p)], [c_void_p], [c_void_p]
usb.libusb_set_configuration.argtypes = usb.libusb_claim_interface.argtypes = [c_void_p, c_int]
usb.libusb_close.argtypes, usb.libusb_error_name.restype = [c_void_p], ctypes.c_char_p
news, mine = [], {}


@ctypes.CFUNCTYPE(c_int, c_void_p, c_void_p, c_uint, c_void_p)
def heard(context, device, event, _):
    usb.libusb_ref_device(device)
    news.append((event, device))
    return 0


def main() -> None:
    assert usb.libusb_init(None) == 0, "no USB"
    assert usb.libusb_hotplug_register_callback(None, CAME | LEFT, ENUMERATE, 0x08E6, 0x4433, ANY, heard, None, None) == 0, "no news of devices"
    while True:
        usb.libusb_handle_events_timeout(None, (c_long * 2)(1, 0))
        while news:
            event, device = news.pop(0)
            if event == LEFT:
                if handle := mine.pop(device, None):
                    usb.libusb_close(handle)
                print("it left", flush=True)
            else:
                handle = c_void_p()
                said = usb.libusb_open(device, byref(handle)) or usb.libusb_set_configuration(handle, 1) or usb.libusb_claim_interface(handle, 0)
                print("it came:", usb.libusb_error_name(said).decode(), flush=True)
                if said == 0:
                    mine[device] = handle
                elif handle:
                    usb.libusb_close(handle)
            usb.libusb_unref_device(device)


if __name__ == "__main__":
    main()
