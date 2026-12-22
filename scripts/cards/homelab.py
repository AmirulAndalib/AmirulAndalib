"""Animated home lab drawings shared by the header and the terminal card.

rack() is the equipment as a front elevation, network() is the path a request takes from the
internet to a container. Everything moves through CSS transforms, opacity and dash offsets,
so prefers-reduced-motion stops all of it and the resting frame is a complete drawing.
"""

from __future__ import annotations

from common import Palette

MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

LAB_CSS = (
    "<style>"
    ".led{animation:led 1.6s steps(1) infinite}"
    ".spin{animation:spin 2.2s linear infinite}"
    ".load{transform-box:fill-box;transform-origin:center bottom;animation:load 2.4s ease-in-out infinite}"
    ".seek{animation:seek 2.8s ease-in-out infinite}"
    ".tx{stroke-dasharray:3 13;animation:tx 1.1s linear infinite}"
    ".rx{stroke-dasharray:3 13;animation:rx 1.5s linear infinite}"
    ".wave{animation:wave 2.4s ease-out infinite}"
    ".hoist{animation:hoist 6s ease-in-out infinite}"
    "@keyframes led{0%,100%{opacity:1}35%{opacity:.25}50%{opacity:1}70%{opacity:.25}85%{opacity:1}}"
    "@keyframes spin{to{transform:rotate(360deg)}}"
    "@keyframes load{0%,100%{transform:scaleY(1)}30%{transform:scaleY(.45)}60%{transform:scaleY(.8)}80%{transform:scaleY(.3)}}"
    "@keyframes seek{0%,100%{transform:translateX(0)}40%{transform:translateX(26px)}65%{transform:translateX(9px)}}"
    "@keyframes tx{to{stroke-dashoffset:-16}}"
    "@keyframes rx{to{stroke-dashoffset:16}}"
    "@keyframes wave{0%{opacity:.15}35%{opacity:1}100%{opacity:.15}}"
    "@keyframes hoist{0%,55%,100%{transform:translateY(0)}20%,35%{transform:translateY(-13px)}}"
    "@media (prefers-reduced-motion:reduce)"
    "{.led,.spin,.load,.seek,.tx,.rx,.wave,.hoist{animation:none}}"
    "</style>"
)

RACK_W, RACK_H = 200, 246
NETWORK_W, NETWORK_H = 430, 150


def _label(
    x: float, y: float, value: str, p: Palette, size: int = 10, anchor: str = "start"
) -> str:
    return (
        f'<text x="{x:g}" y="{y:g}" font-family="{MONO}" font-size="{size}" font-weight="600" '
        f'fill="{p.muted}" text-anchor="{anchor}">{value}</text>'
    )


def _led(x: float, y: float, colour: str, period: float, delay: float) -> str:
    return (
        f'<circle class="led" style="animation-duration:{period:g}s;animation-delay:-{delay:g}s" '
        f'cx="{x:g}" cy="{y:g}" r="2" fill="{colour}"/>'
    )


def fan(cx: float, cy: float, r: float, p: Palette) -> str:
    """A seven-blade case fan. The outer group places it, the inner one spins on its origin."""
    blade = f"M0 0C{r * 0.1:.1f} {-r * 0.5:.1f} {r * 0.35:.1f} {-r * 0.8:.1f} {r * 0.62:.1f} {-r * 0.62:.1f}C{r * 0.5:.1f} {-r * 0.4:.1f} {r * 0.3:.1f} {-r * 0.2:.1f} 0 0Z"
    blades = "".join(
        f'<path d="{blade}" transform="rotate({i * 360 / 7:.1f})" fill="{p.muted}" fill-opacity=".75"/>'
        for i in range(7)
    )
    return (
        f'<g transform="translate({cx:g} {cy:g})">'
        f'<circle r="{r:g}" fill="{p.bg}" stroke="{p.border}" stroke-width="1.5"/>'
        f'<g class="spin">{blades}</g>'
        f'<circle r="{r * 0.2:.1f}" fill="{p.accent}"/></g>'
    )


def rack(x: float, y: float, p: Palette) -> str:
    """Front of the rack: router, server with its fan, two NVMe drives, container load."""
    left, width = 17, RACK_W - 34

    def unit(top: float, height: float) -> str:
        return (
            f'<rect x="{left}" y="{top:g}" width="{width}" height="{height:g}" rx="3" '
            f'fill="{p.track}" stroke="{p.border}"/>'
        )

    parts = [
        (
            f'<rect x="0.5" y="0.5" width="{RACK_W - 1}" height="{RACK_H - 9}" rx="5" fill="{p.bg}" '
            f'stroke="{p.border}" stroke-width="1.5"/>'
        ),
        # Feet.
        f'<rect x="18" y="{RACK_H - 8}" width="22" height="6" rx="1.5" fill="{p.border}"/>',
        f'<rect x="{RACK_W - 40}" y="{RACK_H - 8}" width="22" height="6" rx="1.5" fill="{p.border}"/>',
    ]
    for hole in range(12):
        cy = 16 + hole * 18.6
        parts.append(f'<circle cx="8.5" cy="{cy:.1f}" r="1.8" fill="{p.border}"/>')
        parts.append(
            f'<circle cx="{RACK_W - 8.5}" cy="{cy:.1f}" r="1.8" fill="{p.border}"/>'
        )

    # Router: the Flint 2 has six Ethernet ports, each with its own link light.
    parts += [unit(12, 42), _label(left + 9, 27, "FLINT 2", p)]
    parts.append(
        _led(left + 13, 41, p.green, 3.2, 0.4) + _led(left + 22, 41, p.accent, 1.1, 0.2)
    )
    for i in range(6):
        px = left + 65 + i * 16
        parts.append(
            f'<rect x="{px}" y="30" width="12" height="14" rx="1.5" fill="{p.bg}" stroke="{p.border}"/>'
            f'<path d="M{px + 3.5} 44v-4h5v4" fill="none" stroke="{p.border}"/>'
        )
        parts.append(
            _led(
                px + 6,
                23,
                p.green if i % 3 else p.amber,
                0.7 + i * 0.23,
                0.31 * i + 0.1,
            )
        )

    # Server.
    parts += [unit(60, 66), _label(left + 9, 76, "NUC 16 PRO", p)]
    parts.append(
        f'<circle cx="{left + 15}" cy="110" r="5" fill="none" stroke="{p.green}" stroke-width="1.5"/>'
    )
    parts.append(
        f'<path d="M{left + 15} 103.5v5" stroke="{p.green}" stroke-width="1.5" stroke-linecap="round"/>'
    )
    for i in range(3):
        parts.append(
            f'<rect x="{left + 31 + i * 19}" y="106" width="14" height="6" rx="1" fill="{p.bg}" stroke="{p.border}"/>'
        )
    for i in range(4):
        parts.append(
            f'<path d="M{left + 10} {84 + i * 4}h66" stroke="{p.border}" stroke-linecap="round"/>'
        )
    parts.append(fan(left + width - 34, 93, 25, p))

    # Storage: each bar is a head seeking along a drive.
    parts += [unit(132, 40), _label(left + 9, 156, "NVMe", p)]
    for i in range(2):
        by = 138 + i * 15
        parts.append(
            f'<rect x="{left + 48}" y="{by}" width="88" height="12" rx="2" fill="{p.bg}" stroke="{p.border}"/>'
            f'<rect class="seek" style="animation-duration:{2.8 - i * 0.9:g}s" x="{left + 52}" y="{by + 4}" '
            f'width="{52 - i * 14}" height="4" rx="2" fill="{p.accent}"/>'
        )
        parts.append(
            _led(left + 148, by + 6, p.green if i else p.amber, 0.5 + i * 0.4, 0.2)
        )

    # Containers.
    parts += [
        unit(178, 48),
        _label(left + 9, 198, "DOCKER", p),
        _label(left + 9, 213, "90+ up", p),
    ]
    heights = (18, 30, 24, 34, 14, 26, 32, 20, 28, 16, 34, 22)
    for i, height in enumerate(heights):
        parts.append(
            f'<rect class="load" style="animation-duration:{1.7 + (i * 7 % 5) * 0.35:.2f}s;animation-delay:-{i * 0.37:.2f}s" '
            f'x="{left + 58 + i * 8.4:.1f}" y="{220 - height}" width="5.6" height="{height}" rx="1" '
            f'fill="{p.green if i % 4 else p.accent}"/>'
        )
    return f'<g transform="translate({x:g} {y:g})">{"".join(parts)}</g>'


def _container(
    x: float, y: float, colour: str, p: Palette, hoisted: bool = False
) -> str:
    ribs = "".join(
        f'<path d="M{x + 5 + i * 5:g} {y + 3:g}v7" stroke="{p.bg}" stroke-opacity=".55"/>'
        for i in range(5)
    )
    box = f'<rect x="{x:g}" y="{y:g}" width="30" height="13" rx="1.5" fill="{colour}"/>{ribs}'
    if not hoisted:
        return box
    cable = f'<path d="M{x + 15:g} {y - 22:g}v22" stroke="{p.muted}"/>'
    return f'<g class="hoist">{cable}{box}</g>'


def network(x: float, y: float, p: Palette, scale: float = 1) -> str:
    """Internet, Pangolin gateway, router and server, with traffic on the cables."""
    floor = 104
    parts = []
    # Cables first so the devices sit on top. Two lanes: requests in, responses out.
    for x1, x2 in ((62, 128), (162, 224), (296, 344)):
        parts.append(
            f'<path d="M{x1} {floor - 9}H{x2}M{x1} {floor - 3}H{x2}" stroke="{p.border}" stroke-width="2"/>'
            f'<path class="tx" d="M{x1} {floor - 9}H{x2}" stroke="{p.accent}" stroke-width="3" stroke-linecap="round"/>'
            f'<path class="rx" d="M{x1} {floor - 3}H{x2}" stroke="{p.green}" stroke-width="3" stroke-linecap="round"/>'
        )
    stroke = f'fill="{p.track}" stroke="{p.muted}" stroke-width="1.5" stroke-linejoin="round"'

    # Internet.
    parts.append(
        f'<path d="M16 {floor}a13 13 0 0 1-1-26a19 19 0 0 1 36-6a16 16 0 0 1 5 32z" {stroke}/>'
    )
    # Gateway: a shield, the only thing exposed to the outside.
    parts.append(
        f'<path d="M145 {floor - 42}l18 6v14c0 13-8 19-18 23c-10-4-18-10-18-23v-14z" {stroke}/>'
        f'<path d="M137 {floor - 21}l6 6l11-12" fill="none" stroke="{p.green}" stroke-width="2.5" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
    )
    # Router with four aerials.
    for ax, lean in ((230, -5), (248, -2), (272, 2), (290, 5)):
        parts.append(
            f'<path d="M{ax} {floor - 16}l{lean} -30" stroke="{p.muted}" stroke-width="3.5" stroke-linecap="round"/>'
        )
    for i, r in enumerate((8, 15, 22)):
        parts.append(
            f'<path class="wave" style="animation-delay:{i * 0.28:.2f}s" d="M{260 - r * 0.77:.1f} {floor - 50 - r * 0.64:.1f}'
            f'A{r} {r} 0 0 1 {260 + r * 0.77:.1f} {floor - 50 - r * 0.64:.1f}" fill="none" stroke="{p.accent}" '
            f'stroke-width="2" stroke-linecap="round"/>'
        )
    parts.append(
        f'<rect x="222" y="{floor - 18}" width="76" height="18" rx="4" {stroke}/>'
    )
    for i in range(5):
        parts.append(
            _led(
                234 + i * 9,
                floor - 9,
                p.green if i != 2 else p.amber,
                0.8 + i * 0.27,
                0.2 * i,
            )
        )
    # Server with containers stacked on it; the crane keeps bringing one more.
    parts.append(
        f'<rect x="342" y="{floor - 32}" width="76" height="32" rx="5" {stroke}/>'
    )
    parts.append(fan(400, floor - 16, 11, p))
    parts.append(
        _led(354, floor - 22, p.green, 2.6, 0.3)
        + _led(354, floor - 10, p.accent, 0.6, 0.1)
    )
    parts.append(
        f'<path d="M363 {floor - 21}h18M363 {floor - 16}h18M363 {floor - 11}h18" stroke="{p.border}" stroke-width="1.5"/>'
    )
    top = floor - 32
    parts += [
        _container(347, top - 13, p.accent, p),
        _container(381, top - 13, p.green, p),
        _container(347, top - 27, p.amber, p),
        _container(381, top - 27, p.accent, p, hoisted=True),
    ]
    for cx, label in (
        (32, "Internet"),
        (145, "Pangolin"),
        (260, "Flint 2"),
        (380, "NUC 16 Pro"),
    ):
        parts.append(
            f'<text x="{cx}" y="{floor + 22}" font-size="12" fill="{p.muted}" text-anchor="middle">{label}</text>'
        )
    return (
        f'<g transform="translate({x:g} {y:g}) scale({scale:g})">{"".join(parts)}</g>'
    )
