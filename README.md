![License](https://img.shields.io/github/license/OliPi-Project/olipi-moode)
![Python](https://img.shields.io/badge/python-3.9+-blue)
![Platform](https://img.shields.io/badge/platform-Raspberry%20Pi-red)
![Discord](https://img.shields.io/discord/1410910825870266391?logo=discord&logoColor=white&logoSize=auto&label=Discord&color=blue&link=https%3A%2F%2Fdiscord.gg%2Fpku67XsFEE)
![GitHub Release](https://img.shields.io/github/v/release/OliPi-Project/olipi-core?include_prereleases&sort=date&display_name=tag)

# OliPi Core

OliPi Core is the base for creating Python3 user interface to display on i2c/SPI screens with control via IR remote and/or GPIO buttons. And now with MPR121 capacitive touch module.

---

## ❔ What's new?

Release Note:

    Latest updates:

    - Add keyboard controls
    - Add Support for HDMI screens using the Raspberry Pi framebuffer with VBlank synch.
    - ADD support for HDMI Tkinter overlay if a X11 environment is available.
    - Change Font scalling
    - Add common TARGET_FPS instead of "refresh_interval".
    - Add support for screen SSD1305 128x32 2.2"
    - Optimize display rendering and refresh performance:
      - Introduce a centralized C-based RGB565 converter shared across supported display drivers.
      - Optimize RGB888/RGB to RGB565 pixel conversion.
      - Support rotation, color inversion and RGB/BGR pixel formats directly in the C converter.
      - Add direct access to Pillow image memory to avoid the overhead of `tobytes()` when supported.
      - Keep a fallback conversion path for unsupported Pillow versions.
      - Add direct framebuffer memory access and optimized framebuffer writes.
      - Optimize SPI framebuffer transfers and `txbuflen` settings for ST7735, ST7789 and SSD1351 displays.

    - Add and rework spinner for busy message
    - ST7789V 1.9" now use ST7789V.py script
    - Resolution are saved in config.ini when configure screen during install
    - SSD1306, SSD1315 and SSD1309 SPI are now supported

    - Add support for MPR121 capacitive touch with a beginnings of gesture support
    - Add independent debounce settings depending on input
    - Add support for ST7789 2.4" & 2.8"
    - Add invert options & diag, can be configured in ini
    - Better rotary management with GPIO interup 
    - And other odds and ends

## 📦 System requirements

- **Operating system**: Raspberry Pi Os .

- **Hardware**: 
  
      - Raspberry Pi (Zero 2W, 3, 4, 5) 
      - I2C/SPI Screen. 
      - IR receiver type TSOP38 or similar (if used)
      - Push Button and/or Rotary Encoder (if used)
      - MPR121 capacitive touch module (if used)

  **Screens supported**:
  
        | Screen      | Resolution | Diag (") | Color      | 
        | ----------- | ---------- | -------- | ---------- |
        | HDMI        | all        | all      | RGB        |
        | SSD1305 I2C | 128×32     | 2.2      | Monochrome |
        | SSD1305 SPI | 128×32     | 2.2      | Monochrome |
        | SSD1306 I2C | 128×64     | 0.96     | Monochrome |
        | SSD1315 I2C | 128×64     | 0.96     | Monochrome |
        | SSD1309 I2C | 128×64     | 2.49     | Monochrome |
        | SSD1306/09/15 SPI | 128×64 | 0.96 - 2.49  | Monochrome |
        | SSD1351     | 128×128    | 1.5      | RGB        |
        | ST7735R     | 128×160    | 1.77     | RGB        |
        | ST7789 1.9" | 170×320    | 1.9      | RGB        |
        | ST7789 2" 2.4" 2.8" | 240×320 | 2.0 to 2.8   | RGB      |


### More Documentation to come ...


## 📄 License

License and attribution

This project is licensed under the GNU General Public License v3.0 (GPLv3).  
See the [LICENSE](./LICENSE) file for details.

## ⚠️ **Disclaimer**

The software and other items in this repository are distributed under the [GNU General Public License Version 3](https://github.com/Trachou2Bois/olipi-moode/blob/main/LICENSE), which includes the following disclaimer:

> 15. Disclaimer of Warranty.  
>     THERE IS NO WARRANTY FOR THE PROGRAM, TO THE EXTENT PERMITTED BY APPLICABLE LAW. EXCEPT WHEN OTHERWISE STATED IN WRITING THE COPYRIGHT HOLDERS AND/OR OTHER PARTIES PROVIDE THE PROGRAM "AS IS" WITHOUT WARRANTY OF ANY KIND, EITHER EXPRESSED OR IMPLIED, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE. THE ENTIRE RISK AS TO THE QUALITY AND PERFORMANCE OF THE PROGRAM IS WITH YOU. SHOULD THE PROGRAM PROVE DEFECTIVE, YOU ASSUME THE COST OF ALL NECESSARY SERVICING, REPAIR OR CORRECTION.
> 
> 16. Limitation of Liability.  
>     IN NO EVENT UNLESS REQUIRED BY APPLICABLE LAW OR AGREED TO IN WRITING WILL ANY COPYRIGHT HOLDER, OR ANY OTHER PARTY WHO MODIFIES AND/OR CONVEYS THE PROGRAM AS PERMITTED ABOVE, BE LIABLE TO YOU FOR DAMAGES, INCLUDING ANY GENERAL, SPECIAL, INCIDENTAL OR CONSEQUENTIAL DAMAGES ARISING OUT OF THE USE OR INABILITY TO USE THE PROGRAM (INCLUDING BUT NOT LIMITED TO LOSS OF DATA OR DATA BEING RENDERED INACCURATE OR LOSSES SUSTAINED BY YOU OR THIRD PARTIES OR A FAILURE OF THE PROGRAM TO OPERATE WITH ANY OTHER PROGRAMS), EVEN IF SUCH HOLDER OR OTHER PARTY HAS BEEN ADVISED OF THE POSSIBILITY OF SUCH DAMAGES.

This means the user of this software is responsible for any damage resulting from its use, regardless of whether it is caused by misuse or by a bug in the software.
