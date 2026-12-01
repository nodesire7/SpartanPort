"""生成网盘二维码（离线，不依赖任何图片服务）。

产物 ``localization/zh-CN/overlay/netdisk-qr.png`` 由 ``apply.py`` 在构建期内嵌进启动器，
扫描指向 GBTGAME 网盘。重新生成::

    python make_qr.py
"""

from pathlib import Path

import qrcode

NETDISK_URL = "https://pan.gbtgame.me/"
OUT = Path(__file__).resolve().parent.parent / "overlay" / "netdisk-qr.png"


def main() -> None:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(NETDISK_URL)
    qr.make(fit=True)
    image = qr.make_image(fill_color="#101010", back_color="#ffffff")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUT)
    print(f"{OUT}  ({image.size[0]}x{image.size[1]})  -> {NETDISK_URL}")


if __name__ == "__main__":
    main()
