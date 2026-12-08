"""Low-poly body styles based on the vehicle references for the resident map."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class CarStyle:
    color: str
    half_width: float
    half_length: float
    shoulder: float
    roof: float
    bonnet: float
    cabin_depth: float
    corner: float
    wheel_radius: float
    fascia: str
    roof_color: str | None = None
    wing: bool = False


# Different dimensions and glazing profiles make the silhouettes distinct at both viewing heights.
CAR_STYLES = (
    CarStyle("#dc9d1a", .91, 2.12, .84, 1.40, 1.12, .97, .22, .32, "coupe"),
    CarStyle("#deddd4", 1.00, 2.25, .76, 1.23, 1.31, .90, .36, .34, "oval", "#252e34", True),
    CarStyle("#d6372e", .98, 2.23, .69, 1.15, 1.23, .86, .30, .32, "splitter", wing=True),
    CarStyle("#efd040", 1.00, 2.27, .72, 1.16, 1.29, .99, .40, .33, "wedge"),
    CarStyle("#aa302b", 1.00, 2.37, 1.02, 1.61, 1.04, 1.23, .18, .37, "chrome"),
    CarStyle("#e2e7e3", 1.01, 2.33, 1.16, 1.84, 1.01, 1.62, .18, .38, "suv", "#44555d"),
)


def _front_trim(face, local, style):
    front = style.half_length + .035
    height = style.shoulder
    metal = "#b2bcbf"

    def panel(coords, color):
        face([local(horizontal, front, z) for horizontal, z in coords], color)

    if style.fascia == "oval":
        outline = [(.30 * math.cos(i * math.tau / 16), .54 + .22 * math.sin(i * math.tau / 16))
                   for i in range(16)]
        panel(outline, metal)
        panel([(x * .89, .54 + (z-.54) * .85) for x, z in outline], "#252d30")
    elif style.fascia in ("chrome", "suv", "coupe"):
        top = height - .10
        bottom = .40 if style.fascia != "suv" else .80
        upper_width = {"chrome": .34, "suv": .45, "coupe": .40}[style.fascia]
        lower_width = upper_width - (.09 if style.fascia == "coupe" else .025)
        panel([(-lower_width, bottom), (lower_width, bottom),
               (upper_width, top), (-upper_width, top)], metal)
        panel([(-lower_width+.035, bottom+.035), (lower_width-.035, bottom+.035),
               (upper_width-.035, top-.03), (-upper_width+.035, top-.03)], "#263034")
        if style.fascia == "chrome":
            for blade in range(-4, 5):
                x = blade * .061
                panel([(x-.009, bottom+.038), (x+.009, bottom+.038),
                       (x+.009, top-.03), (x-.009, top-.03)], "#d0d6d5")
        elif style.fascia == "suv":
            for offset in (.07, .13, .19):
                z = bottom + offset
                panel([(-.38, z), (.38, z), (.40, z+.017), (-.40, z+.017)], "#9caab0")
    else:
        panel([(-.72, .29), (.72, .29), (.55, height-.12), (-.55, height-.12)], "#242d30")
        panel([(-.43, .46), (.43, .46), (.34, .51), (-.34, .51)], "#586167")

    for side in (-1, 1):
        outer = style.half_width - style.corner + .06
        inner = outer - .27
        top = height - .055
        angled = .11 if style.fascia in ("wedge", "splitter") else .065
        panel([(side*inner, top-angled), (side*outer, top-.016),
               (side*outer, top+.045), (side*inner, top-.025)], "#fff6dc")


def draw_car(face, solid, x, y, index):
    style = CAR_STYLES[index % len(CAR_STYLES)]
    direction = -1 if y > 0 else 1

    def local(horizontal, longitudinal, height):
        return x + horizontal, y + longitudinal * direction, height

    def ring(width, front, rear, height, chamfer):
        return [local(a, b, height) for a, b in (
            (-width+chamfer, front), (width-chamfer, front),
            (width, front-chamfer), (width, -rear+chamfer),
            (width-chamfer, -rear), (-width+chamfer, -rear),
            (-width, -rear+chamfer), (-width, front-chamfer),
        )]

    width = style.half_width
    length = style.half_length
    shoulder = style.shoulder
    corner = style.corner
    chassis = ring(width*.90, length-.09, length-.07, .24, corner)
    bumper = ring(width, length, length, .44, corner)
    body = ring(width*.98, length-.045, length-.055, shoulder-.12, corner)
    belt = ring(width*.88, style.bonnet, style.cabin_depth + .40, shoulder, .17)
    broad_roof = style.fascia in ("chrome", "suv")
    roof_front = style.bonnet - (.43 if broad_roof else .68)
    roof = ring(width*(.80 if broad_roof else .66), roof_front, style.cabin_depth, style.roof, .15)
    solid(chassis, bumper, "#30383b")
    solid(bumper, body, style.color)
    solid(body, belt, style.color)
    solid(belt, roof, "#233843")
    face(roof, style.roof_color or style.color)

    # A reflection on the windshield, shaped to follow its slope.
    face([local(-width*.42, roof_front+.02, style.roof-.03),
          local(-width*.25, roof_front+.02, style.roof-.03),
          local(width*.13, style.bonnet+.02, shoulder+.02),
          local(-width*.14, style.bonnet+.02, shoulder+.02)], "#687f88")
    _front_trim(face, local, style)

    for side in (-1, 1):
        side_x = side * (width*.91 + .035)
        if broad_roof:
            ledge = shoulder + (style.roof - shoulder) * .10
            face([local(side_x, .95, ledge), local(side_x, -style.cabin_depth, ledge),
                  local(side_x, -style.cabin_depth, ledge+.025), local(side_x, .95, ledge+.025)], "#a5b1b5")
        elif style.fascia in ("oval", "wedge", "splitter"):
            face([local(side*width*.992, -.82, .48), local(side*width*.992, -1.46, .48),
                  local(side*width*.984, -1.58, shoulder-.07), local(side*width*.984, -.99, shoulder-.10)], "#263237")
        rear = -length - .015
        face([local(side*(width-.57), rear, shoulder-.15), local(side*(width-.22), rear, shoulder-.15),
              local(side*(width-.22), rear, shoulder-.061), local(side*(width-.57), rear, shoulder-.066)], "#cb5142")
        for axle in (-length*.64, length*.64):
            for radius, offset, color in (
                (style.wheel_radius, .975, "#232a2e"), (style.wheel_radius*.62, .992, "#9da9ae"),
                (style.wheel_radius*.27, 1.002, "#45525a"),
            ):
                face([local(side * width * offset, axle + radius * math.cos(t * math.tau / 14),
                            style.wheel_radius + radius * math.sin(t * math.tau / 14))
                      for t in range(14)], color)

    if style.wing:
        for side in (-1, 1):
            support = width*.52 * side
            face([local(support-.04,-length+.29,shoulder-.12), local(support+.04,-length+.29,shoulder-.12),
                  local(support+.04,-length+.21,shoulder+.25), local(support-.04,-length+.21,shoulder+.25)], "#353e43")
        face([local(-width*.92,-length+.33,shoulder+.28), local(width*.92,-length+.33,shoulder+.28),
              local(width*.88,-length+.02,shoulder+.33), local(-width*.88,-length+.02,shoulder+.33)],
             style.roof_color or style.color)
