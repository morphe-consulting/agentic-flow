"""Agentic Flow terminal brand banner. Standard library only.
Integrate print_banner(version=...) in the interactive installer, once.
Asset derived from the approved neural-flow logo.
"""
import os
import shutil
import sys

PIXEL_ROWS = {72: ('- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - f1585b ee4c66 ea3d72 e3347a e0307f de2f83 dd2e87 dc2d89 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - f27340 f5674e f55b5b - - - - - - dd2c88 d82c89 d22a8c c32b8c bc298e b12992 aa2a95 a22999 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - f5882f f67b3c - - - - - - - e02e85 dd2c88 db2c8b - - - - - a12897 8f2797 852896 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - f5991e f38e26 - - - - - - - e33480 df2e83 - - - - - - - - - 7d2696 772796 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - f9a311 f8a017 - - f88237 fb8833 f97e31 - - eb387a e6337f - - - - - - - - - - - 71269b - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - f9ac09 - - fa8b33 f78335 fb8735 - - f13f75 f03c7a - - - - - - - ea357a f73988 e13786 - - 71279d 71289b - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - f9be00 fcbd02 fbb403 - f89629 fa8f31 - - - f5476e f34273 - - - - - - - ea367e e9347d df3386 c82a91 - - - 6f269f - f6b904 fdc400 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - fac201 fbc101 fabd01 - - fa9829 - - - - f54b6f - - - f64278 f13c7e ed3483 - - e33481 - b62c8f b115a7 ffd600 ffb800 - 7228a0 - ffc800 ffc402 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - fbc501 fbc200 - fbc001 - fba125 fb9b2b - - - f95267 f64e6c - - f84378 f73f79 ea397c ec3484 e02f86 e93190 e53182 - b92b93 - - - - 7229a0 6c24a8 934f7f - - ff8c32 fb882c - - - - - - - - - - - - - - - ef5664 ec4c6d e63c78 e43680 - - - - - - - - - - - - - - - - -', '- fcc700 fbc501 - fcc102 fdc101 - - fb9629 fd9a2e fc8831 - f85466 fb4f6b - - fb417b - - - - de2d8f c72a94 b42a94 - - e7407e ff4679 6323a5 6f25a1 - 6e26a7 - - - - fa487c - - - - - - - - - - - - - ed5e58 ea5660 - - e4327f e13082 - - - - - - - - - - - - - - - -', '- fac400 - - fbbf00 fbbd01 - - - fd932d - - fa5767 - - - - - - - - bc2b94 bb2a94 a62998 9c2a9c - - b0348f 6f25a2 - - - 6d25a7 f88134 - f13a7c ff589b f44175 - - - - - - - - - - - f0674f - - - - - df2d82 de2e83 - - - - - - - - - - - - - - -', '- fcc500 - - - fcb801 - - - - - - fa5467 - - - - - e13092 d73094 cc2d94 c22992 - - 95289a 8b289d - 7225a2 - - 862ba0 - 6821aa bf5d61 ff9223 - ff4979 - 94358e - - - - - - - - - f17049 - - - - - - - dc2d84 de2b84 - - - - - - - - - - - 5f249f 5d23a0 -', 'ffc600 fac400 - - - fbb405 fbb008 - - - - - fa5467 - - f13e81 ec3887 e5338b dd3090 d12d92 - - - - - 85279c 8c2caf 7b289e - - 842b9c - 7129a1 621fae - 843097 822c9b - - e96948 f6743c - - - - - - f57a44 f37446 - - - - - - - - db2c86 - - - - - - - - - 65269d 61249e 5c219e - -', '- fac201 - - - - fba910 fda21d - - - - fa5369 f84b75 f4467b f23e82 ea3684 - - - - - - a22ba0 932a9f 84289b - 7226a3 7128a3 - - - 6b28a5 6e2aa3 - 852d96 ad3bb3 97338f - - f7743a f24e71 e94f72 - - - f68336 f47b3d - - - - - - - - - d82c87 d82d89 - - - - - - - 68249d 65249d - - - -', '- fac001 - - - - - fc9d22 fd952c ff8734 fd7847 fc635e f9526b - - - - - - d02e92 c32e97 b42b99 aa299d a02a9e - - - - 6c28a5 6f29a8 - - 6a29a7 722ba3 913598 - 7e2a96 - - - f76b42 f96a4a - c5467c fbab09 f7961a - - - - - - - - - - - - d52c89 - - - - - - - 6a259c - - - - -', '- - fbb708 - - - - - - fd7742 fc6e4f - - - - - ee3788 e3338c d92e8d cd2d92 bf2c95 - - - - - ee3f7b eb3f7f - 6c28a5 6927a7 - 6928a4 7b2d9e 8d3493 - - - f34773 f24672 - - - ff9826 - - - - - - - - - - - - - - d42c89 d42e8e - - - - - 72259d - - - - - -', '- - f7ae11 f9ab18 fbab21 - - - fb7f43 fa7248 - - - - f53f7c f23b82 e93585 - - - - - - - - - - - - - 6727a6 6b29a6 6725a6 - - f24575 ff538e f54675 - - - f98b38 f98c33 - - - - - - - - - - - - - - - - cd2c8c - - - - 7d259c 74249c - - - - - -', '- - - - faa522 fa9a2a fc9032 fa873a fd7c46 f96f4a - - f7486e f34573 f33f7b - - - - - - - a0299d 9828a0 8c279e 8528a0 7827a3 7026a6 - - 6929a1 5e1fae f7a320 fca81a - f33082 fd4682 - - fa8938 fa8a38 f78a35 - - - - - - - - - - - - - - - - - c62a8a c12a90 b82b93 9f2899 8e2799 83259a - - - - - - -', '- - - - - - - - f97047 fb6e49 - - f6486e - - - - - - - b82d9c ac299d a1299e 93289c - - - 6d27a6 6726a6 - 692aa0 5d20aa - faa71e fa9c27 fa952f f88c34 fb8d37 fb8b3c f98939 - - - - - - - - - - - - - - - - - - - - - b32a90 9f2996 - - - - - - - - -', '- - - - - - - - f46b4c f66c4e - - f64572 - - - - - ce2c92 c32c96 b62b99 - - - - - - - 6225ab 6023aa 6426a7 672aa3 - - - fb9035 fb8b3b - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - f36058 f35763 - f54274 f03d7a - - de2f8d d52d8e cd2c91 - - - - - - - - - 6122ab 6425af 6126a6 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - ef5066 f14873 e93e79 e8367d e93385 db3086 d92d8c d32e92 - - 9028ad 982bbb 8627a6 7f269f - - - - 6524ad 6425ae - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - eb4170 ea3c79 e0337d - - - d12d92 c22c94 b72a95 - 8e29a6 88279f 7f26a0 7827a3 6d24a2 6523a5 6324aa 6324aa - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - - - - - - - ae2a94 a92b97 - 8e269d - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - - - - - - - - a02999 9e299e 87279c - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - - - - - - - - - 91269d 8828a2 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - - - - - - - - - - 8529a7 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - - - - - - - - - - 74249b - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -'), 48: ('- - - - - - - - - e9367b e23082 df2e88 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - f36e44 ef5b53 ee4b66 e43575 - e12f8a d92c87 d62c8b c12b8d b82a93 a72a95 - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - f58b2a f4773b - - - - e02f83 d82b85 - - - - 912695 822696 - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - f69f16 f79a1c - f98433 fc8031 - ea397b e13381 - - - - - - 772699 742899 - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - fcb404 fab007 - f98c31 fb8436 - f23d77 - - - - - ea367b e23482 - - 6a22a2 - f7bc04 - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - fbc201 fbbb01 - fa962c - - - f5486f - f34275 f33b82 - - f1387b b81c9e df7e39 ffe100 530cc3 d4922e ffcd00 - - - - - - - - - - - - - - - - - - - - - - - - - -', '- fbc600 fbc300 fac002 - fb9a29 fb912f - f75168 - f44073 f34076 f43a83 e13082 da2f87 c12d91 b32797 - - 6622a5 792f9b - ff8b26 f38233 - - - - - - - - - ec5d5a ea5563 f3427b e1337f - - - - - - - - - - -', 'fbc400 fac500 - fdbf01 - - fb8f2b - f85569 - - - - - c1298f af2995 - - a42e94 5c21a6 - 6920ab - f94e6a f54177 - - - - - - - ef684d ee6152 - - - e02e83 - - - - - - - - - -', 'fcc600 - - fbb601 - - - - f95666 - - - d52f8c c92d91 - - 94289b 8127a3 6a22a4 - 8b2b9e 6a26a3 b0576a - e7397c 97358c - - - - - - f27148 - - - - d92d82 dc2d84 - - - - - - 60249c 5e249e -', 'fac100 - - - fbaa11 - - - f85169 f14478 f03d81 e63488 - - - 9e2a9a 8b289b 7a25a4 7127a5 - - 6c28a3 - 802b99 862e94 - f37737 f56057 - - - f67d3e - - - - - - d72d87 - - - - - 67249e 61249d - -', '- fbbc03 - - - fc9524 fd813e fb6957 f84f6c - - - da2e93 c92e99 ae2b98 9f2a9a - - b4338e 6426aa - 6725ac 7c2f9c - - f04676 f44c68 - - ed8d2a f7971b - - - - - - - d42c88 d52d8a - - - 70249e 69259c - - -', '- f9b30d f8ac18 - - - fb7149 - - f03f78 ee3881 e43489 da3090 - - - - - - - 6728a7 6e2ba0 - f03982 fd4279 - - fb8f36 fc942c - - - - - - - - - - ce2c8b - - - 76249d - - - -', '- - fba41f f89a27 fa8c33 fd7b44 - - f6476f f03f75 - - - - a52899 98279e 8b289e 7224a7 6724a4 - 5b1dae a65c67 ffb608 f75c5f f65567 fb9630 f88c34 f88937 - - - - - - - - - - - - bf2a8f aa2a9a 8a2799 - - - - -', '- - - - - f56a4d f7704c - f5476f - - - c72b91 b72b95 ab2793 - - - - 6324ab 6426a6 - - fb9c27 fb9b2a fb8739 - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - f25a5c - ef3f79 e9357f e2308d d02d8b cb2b8b - 8f29b9 - - - - 6124aa 6226a5 - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - e9466b ee3b7f e13180 e1318b cc2d8e be2c92 - 8c28aa 8427a0 7526a2 6825a7 6223a9 5e23a5 - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - ac2b96 92289a 8a259d - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - - 8f279d 80259f - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - - 7f259e 7a269f - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -', '- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -')}

def _color(code, background=False, truecolor=True):
    r, g, b = (int(code[i:i+2], 16) for i in (0, 2, 4))
    base = 48 if background else 38
    if truecolor:
        return f"\x1b[{base};2;{r};{g};{b}m"
    # xterm-256 cube, choosing nearest six-level palette.
    levels = (0, 95, 135, 175, 215, 255)
    rr, gg, bb = (min(range(6), key=lambda i: abs(levels[i]-v)) for v in (r,g,b))
    return f"\x1b[{base};5;{16+36*rr+6*gg+bb}m"

def render_banner(version=None, *, columns=None, color=None, truecolor=None, stream=None):
    """Render a static, bounded banner; no terminal side effects.

    Color defaults to interactive output only; honor NO_COLOR and TERM=dumb.
    Version is optional and supplied by the installer, never hard-coded.
    """
    stream = sys.stdout if stream is None else stream
    title = "Agentic Flow" + (f"  {version}" if version else "")
    if columns is None:
        columns = shutil.get_terminal_size((80, 24)).columns
    if color is None:
        color = bool(getattr(stream, "isatty", lambda: False)()) and os.environ.get("TERM") != "dumb" and "NO_COLOR" not in os.environ
    encoding = getattr(stream, "encoding", None) or "utf-8"
    try:
        "▀▄".encode(encoding)
    except (UnicodeError, LookupError):
        color = False
    if not color or columns < 50:
        return title
    if truecolor is None:
        truecolor = os.environ.get("COLORTERM", "").lower() in {"truecolor", "24bit"}
    width = 72 if columns >= 74 else 48
    rows = PIXEL_ROWS[width]
    reset = "\x1b[0m"
    output = []
    for i in range(0, len(rows), 2):
        line = []
        for top, bottom in zip(rows[i].split(), rows[i+1].split()):
            if top == bottom == "-":
                line.append(" ")
            elif top == "-":
                line.append(_color(bottom, truecolor=truecolor) + "▄" + reset)
            elif bottom == "-":
                line.append(_color(top, truecolor=truecolor) + "▀" + reset)
            else:
                line.append(_color(top, truecolor=truecolor) + _color(bottom, True, truecolor) + "▀" + reset)
        output.append("".join(line).rstrip())
    return "\n".join(output) + "\n" + title

def print_banner(version=None, *, stream=None):
    stream = sys.stdout if stream is None else stream
    print(render_banner(version, stream=stream), file=stream)

if __name__ == "__main__":
    print_banner()
