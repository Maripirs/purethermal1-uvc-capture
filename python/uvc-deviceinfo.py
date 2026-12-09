#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from uvctypes import *

def main():
  ctx = POINTER(uvc_context)()

  res = libuvc.uvc_init(byref(ctx), 0)
  if res < 0:
    print(format_uvc_error("uvc_init", res))
    exit(1)

  try:
    devh = open_purethermal_or_exit(ctx)
    try:
      ok = print_device_info(devh)
    finally:
      libuvc.uvc_close(devh)
  finally:
    libuvc.uvc_exit(ctx)
  if not ok:
    exit(1)

if __name__ == '__main__':
  main()
