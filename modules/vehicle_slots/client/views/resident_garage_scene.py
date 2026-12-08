"""Sa bàn liên thông theo dữ liệu ô đỗ. Đơn vị hình học là mét."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QImage, QLinearGradient, QPainter,
                           QPen, QPixmap, QPolygonF, QTransform, qRgb)
from PySide6.QtWidgets import QApplication, QToolButton, QWidget

from modules.vehicle_slots.client.views.garage_car_models import draw_car


STATUS = {"trong": "#1F6F54", "da_phan_cho": "#1F6F54",
          "dang_co_xe": "#D9B061", "ngung_su_dung": "#BF534B"}
REGISTERED_SLOT_COLOR = "#416AA6"
NEAR_CLIP = 0.25
EYE_HEIGHT = 1.65


class ResidentGarageScene(QWidget):
    slot_clicked = Signal(str)

    def __init__(self, parent=None, *, mark_registered=False, label_font="Segoe UI"):
        super().__init__(parent)
        self._mark_registered = mark_registered
        self._label_font = label_font
        self.registered_bays = set()
        self.setMinimumSize(280, 250)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip("Kéo để xoay 360°. Cuộn để thu phóng. Kéo chuột phải để dịch chuyển.")
        self.targets = {}
        self.bays = []
        self.sections = []
        self.motor_areas = []
        self.length = 0
        self._layout_data = None
        self._target = None
        self._focus_label = ""
        self._pulse_step = 0
        self._pulse = QTimer(self)
        self._pulse.setInterval(260)
        self._pulse.timeout.connect(self._blink)
        self._yaw = -12
        self._pitch = 55
        self._zoom = 1.0
        self._origin = (0., -2.4)
        self._eye = (0.0, 0.0)
        self.inside = False
        self._pan = QPointF()
        self._previous = QPointF()
        self._press_position = QPointF()
        self._dragged = False
        self._drag_button = Qt.MouseButton.NoButton
        self._cache = None
        noise = random.Random(14).randbytes(128 * 128)
        self._concrete = QImage(noise, 128, 128, 128, QImage.Format.Format_Indexed8).copy()
        self._concrete.setColorTable([qRgb(150+i//24, 153+i//24, 152+i//24) for i in range(256)])
        self.viewfinder = QToolButton(self)
        self.viewfinder.setObjectName("GarageViewfinder")
        self.viewfinder.setStyleSheet("""
            QToolButton#GarageViewfinder {
                background-color: #1F6F54;
                border: 1px solid #D9B061;
                border-radius: 12px;
                padding: 0;
            }
            QToolButton#GarageViewfinder:hover, QToolButton#GarageViewfinder:focus {
                background-color: #185E46;
                border: 2px solid #D9B061;
            }
            QToolButton#GarageViewfinder:disabled {
                background-color: #52685B;
                border-color: #93AA9C;
            }
        """)
        self.viewfinder.setFixedSize(40, 40)
        self.viewfinder.setIcon(self._binoculars_icon())
        self.viewfinder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.viewfinder.setEnabled(False)
        self.viewfinder.clicked.connect(self._toggle_viewfinder)
        self._update_viewfinder()

    @staticmethod
    def _binoculars_icon():
        pixmap = QPixmap(48, 48)
        pixmap.setDevicePixelRatio(2)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QPainter(pixmap) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor("#F5F4F0"))
            pen.setWidthF(1.7)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(10, 13), QPointF(14, 13))
            for left in (3, 14):
                painter.drawRoundedRect(QRectF(left+1.4, 4, 4.8, 7.6), 1.9, 1.9)
                painter.drawEllipse(QRectF(left, 9.7, 7.3, 8.1))
                painter.drawArc(QRectF(left+1.9, 11.7, 3.6, 4.1), 30*16, 116*16)
        return QIcon(pixmap)

    def _update_viewfinder(self):
        label = "Về góc nhìn từ trên cao" if self.inside else "Vào góc nhìn trong hầm"
        self.viewfinder.setAccessibleName(label)
        self.viewfinder.setToolTip(label)

    def _toggle_viewfinder(self):
        self.set_inside(not self.inside)
        self.setFocus()

    def set_layout(self, maps, zones, *, visible_slots=None):
        if self._layout_data == (maps, zones, visible_slots):
            return
        self._layout_data = maps, zones, visible_slots
        self.bays, self.sections, self.motor_areas, self.targets = [], [], [], {}
        self.registered_bays.clear()
        cars = sorted((z for z in zones.values() if z["ma_loai_xe"] == "O_TO"), key=lambda z: z["ten_khu_vuc"])
        motors = sorted((z for z in zones.values() if z["ma_loai_xe"] == "XE_MAY"), key=lambda z: z["ten_khu_vuc"])
        widths = [max(1, (len(maps.get(z["ma_khu_vuc"], [])) + 1)//2) * 2.7 + 1.2 for z in cars]
        self.length = sum(widths) if widths else 12.5 * len(motors)
        left = -self.length / 2
        for zone, width in zip(cars, widths):
            slots = maps.get(zone["ma_khu_vuc"], [])
            count = (len(slots) + 1) // 2
            stopped = zone.get("trang_thai_khu_vuc") == "ngung_su_dung"
            title = zone["ten_khu_vuc"] + (" · Ngừng dùng" if stopped else "")
            self.sections.append((left, width, title))
            for i, slot in enumerate(slots):
                code = slot["ma_vi_tri"]
                if visible_slots is not None and code not in visible_slots:
                    continue
                x = left + 1.95 + (i % count)*2.7
                y = 5.15 if i < count else -5.15
                state = slot.get("trang_thai_vi_tri", "trong")
                self.targets[code] = (x, y, 1.28, 2.5)
                self.bays.append((x, y, code, state))
                if self._mark_registered and (slot.get("da_dang_ky") or state == "da_phan_cho"):
                    self.registered_bays.add(code)
            left += width
        for i, zone in enumerate(motors):
            width = self.length / len(motors)
            x = -self.length / 2 + (i+.5)*width
            self.motor_areas.append((x, width, zone))
            self.targets[zone["ma_khu_vuc"]] = (x, -11., width/2-.35, 1.8)
        if self._target is not None and self._target not in self.targets:
            self.clear_focus()
        self.viewfinder.setEnabled(self.length > 0)
        self._walk(0, 0)
        self._invalidate()

    @property
    def focused_code(self):
        return self._target

    def clear_focus(self):
        self._target = None
        self._pulse.stop()
        self.update()

    def set_inside(self, inside):
        if self.inside == inside:
            return
        self.inside = inside
        self._update_viewfinder()
        tooltip = ("Kéo để nhìn quanh 360°. Cuộn hoặc dùng WASD, phím mũi tên để di chuyển."
                   if inside else "Kéo để xoay 360°. Cuộn để thu phóng. Kéo chuột phải để dịch chuyển.")
        self.setToolTip(tooltip)
        if inside:
            self._set_walk_camera(-self.length * .46, 0, 0, 0)
        else:
            self._set_overhead_camera()

    def reset_view(self):
        if self.inside:
            self.set_inside(False)
        else:
            self._set_overhead_camera()

    def _set_overhead_camera(self):
        self._origin = (0.0, -2.4 if self.motor_areas else 0.0)
        self._pan = QPointF()
        self._yaw, self._pitch = -12, 55
        self._zoom = 1.0
        self._invalidate()

    def _set_walk_camera(self, x, y, target_x, target_y, target_z=EYE_HEIGHT):
        self._eye = (x, y)
        self._walk(0, 0)
        delta_x, delta_y = target_x - self._eye[0], target_y - self._eye[1]
        self._yaw = math.degrees(math.atan2(-delta_x, delta_y)) % 360
        self._pitch = math.degrees(math.atan2(EYE_HEIGHT - target_z, math.hypot(delta_x, delta_y)))
        self._pan = QPointF()
        self._invalidate()

    def _look_at_from_aisle(self, x, y):
        # View a bay from the circulation lane, without placing the camera inside the vehicle.
        last_row = y < -9
        self._set_walk_camera(x - (0.4 if last_row else 1.5), -8.65 if last_row else 0,
                              x, y, target_z=0.65)

    def locate(self, code, caption):
        if code not in self.targets:
            self.clear_focus()
            return False
        x, y, _, _ = self.targets[code]
        self._target, self._focus_label = code, caption
        if self.inside:
            self._look_at_from_aisle(x, y)
        else:
            self._set_overhead_camera()
        self._pulse_step = 0
        self._pulse.start()
        self._invalidate()
        return True

    def _blink(self):
        self._pulse_step += 1
        if self._pulse_step >= 14:
            self._pulse.stop()
        self.update()

    def _invalidate(self):
        self._cache = None
        self.update()

    def _camera(self):
        yaw, pitch = math.radians(self._yaw), math.radians(self._pitch)
        self._cy, self._sy = math.cos(yaw), math.sin(yaw)
        self._cp, self._sp = math.cos(pitch), math.sin(pitch)
        self._distance = max(60., self.length * 2.2)
        depth = 23 if self.motor_areas else 18
        length = self.length + 3
        span_x = length * abs(self._cy) + depth * abs(self._sy)
        span_y = (length * abs(self._sy) + depth * abs(self._cy)) * abs(self._sp) + 4
        self._scale = min(self.width() / span_x, self.height() / span_y) * self._zoom * .83
        self._focal = min(self.width(), self.height()) * .75 if self.inside else self._scale * self._distance

    def _camera_point(self, x, y, z=0.0):
        origin = self._eye if self.inside else self._origin
        x, y = x - origin[0], y - origin[1]
        height = z - EYE_HEIGHT if self.inside else z
        side = x * self._cy + y * self._sy
        away = y * self._cy - x * self._sy
        depth = away * self._cp - height * self._sp
        distance = depth if self.inside else self._distance + depth
        return side, away * self._sp + height * self._cp, distance

    def _screen_point(self, point):
        side, up, depth = point
        scale = self._focal / max(NEAR_CLIP, depth)
        return QPointF(self.width()/2 + self._pan.x() + side*scale,
                       self.height()/2 + self._pan.y() - up*scale)

    def _project(self, x, y, z=0.0):
        point = self._camera_point(x, y, z)
        return self._screen_point(point), point[2]

    def _project_face(self, points):
        vertices = [self._camera_point(*point) for point in points]
        visible = []
        previous = vertices[-1]
        for vertex in vertices:
            a, b = previous[2], vertex[2]
            if (a >= NEAR_CLIP) != (b >= NEAR_CLIP):
                t = (NEAR_CLIP - a) / (b - a)
                visible.append((previous[0] + t * (vertex[0] - previous[0]),
                                previous[1] + t * (vertex[1] - previous[1]), NEAR_CLIP))
            if b >= NEAR_CLIP:
                visible.append(vertex)
            previous = vertex
        return visible

    def _polygon(self, points):
        return QPolygonF([self._screen_point(pt) for pt in self._project_face(points)])

    @staticmethod
    def _rect(x, y, w, d, z=0):
        return [(x-w/2,y-d/2,z),(x+w/2,y-d/2,z),(x+w/2,y+d/2,z),(x-w/2,y+d/2,z)]

    def _paint_poly(self, p, points, fill, edge=None, weight=1):
        p.setPen(QPen(QColor(edge), weight) if edge else Qt.PenStyle.NoPen)
        p.setBrush(QBrush(fill) if isinstance(fill, (QBrush, QLinearGradient)) else QColor(fill))
        p.drawPolygon(self._polygon(points))

    def _face(self, points, color):
        visible = self._project_face(points)
        if len(visible) < 3:
            return
        polygon = QPolygonF([self._screen_point(point) for point in visible])
        if polygon.boundingRect().intersects(QRectF(self.rect())):
            self._faces.append((sum(point[2] for point in visible) / len(visible), polygon, QColor(color)))

    def _box(self, x, y, z, w, d, h, color):
        base, top = self._rect(x,y,w,d,z), self._rect(x,y,w,d,z+h)
        self._solid(base, top, color)

    def _solid(self, base, top, color):
        c = QColor(color)
        for i in range(len(base)):
            j = (i+1) % len(base)
            self._face([base[i],base[j],top[j],top[i]], c.darker((112,137,125,104)[i%4]))
        self._face(top, c.lighter(110))

    def _text(self,p,xyz,text,size,color,bold=False):
        pos, depth = self._project(*xyz)
        if depth < NEAR_CLIP or not self.rect().adjusted(-20, -20, 20, 20).contains(pos.toPoint()):
            return
        if self.inside:
            size = max(7, min(22, round(size * (6 / max(3.0, depth)))))
        font = QFont(self._label_font)
        font.setPixelSize(size)
        font.setBold(bold)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(QRectF(pos.x()-85,pos.y()-size,170,2*size), Qt.AlignmentFlag.AlignCenter, text)

    def _shadow(self, p, x, y, w, d):
        for extra, opacity in ((.62,14),(.35,22),(.12,41)):
            self._paint_poly(p,self._rect(x+.18,y-.22,w+extra,d+extra),QColor(37,47,52,opacity))

    def _scooter(self, x, y):
        for axle in (-.55, .57):
            for radius, color, side in ((.24, "#2f3738", .08), (.13, "#a9b5b8", .095)):
                for direction in (-1, 1):
                    self._face([(x + side * direction, y + axle + radius * math.cos(i * math.pi / 6),
                                 .26 + radius * math.sin(i * math.pi / 6)) for i in range(12)], color)
        self._box(x, y - .16, .32, .38, .85, .23, "#536b79")
        self._box(x, y - .27, .55, .35, .62, .13, "#293438")
        self._box(x, y + .39, .36, .38, .28, .44, "#a2b1b7")
        self._box(x, y + .43, .80, .68, .065, .065, "#343d40")

    def _pillar(self, x, y):
        self._box(x,y,0,.74,.76,.25,"#5c666a")
        self._box(x,y,.25,.70,.72,1.04,"#e9b736")
        self._box(x,y,1.29,.66,.68,2.03,"#d0d1cc")
        # Diagonal corner guards on the aisle-facing sides.
        face_y=y-.37
        for z in (.33,.74):
            self._face([(x-.34,face_y,z),(x+.34,face_y,z+.29),
                        (x+.34,face_y,z+.44),(x-.34,face_y,z+.15)],"#2f3535")
        self._box(x,y,3.32,.85,.87,.19,"#b7bab5")

    def _draw_room(self, p, width, front, back):
        ceiling = 3.9
        middle = (front + back) / 2
        self._paint_poly(p, self._rect(0, middle, width, back - front, ceiling), "#41494c")
        for y in (front, back):
            self._paint_poly(p, [(-width/2,y,0),(width/2,y,0),(width/2,y,ceiling),(-width/2,y,ceiling)],
                             "#aeb5b5")
            self._paint_poly(p, [(-width/2,y,0),(width/2,y,0),(width/2,y,.74),(-width/2,y,.74)], "#626f72")
        for x in (-width/2, width/2):
            side = math.copysign(1, x)
            self._paint_poly(p, [(x,front,0),(x,back,0),(x,back,ceiling),(x,front,ceiling)], "#929da0")
            self._draw_exit(x, side)

        for x in range(-int(width / 2) + 2, int(width / 2), 4):
            self._box(x, middle, 3.55, .31, back-front, .30, "#727b7e")
            self._box(x + .28, 0, 3.39, .25, 2.65, .12, "#444d50")
            self._box(x + .28, 0, 3.37, .19, 2.59, .045, "#fff8dc")
            if self.motor_areas:
                self._box(x+.28, -10.8, 3.39, .25, 2.0, .12, "#495457")
                self._box(x+.28, -10.8, 3.37, .18, 1.94, .045, "#fbf4dc")
            for y in (-1.82, 1.94):
                self._box(x+2, y, 3.28, 4, .12, .11, "#ae5144")
                self._box(x, y, 3.24, .13, .20, .22, "#80584d")

    def _draw_exit(self, x, side):
        door = x - side * .08
        self._face([(door,-1.55,0),(door,1.55,0),(door,1.55,3),(door,-1.55,3)], "#384b52")
        for row in range(1, 18):
            self._box(door-side*.025, 0, row*.16, .025, 3.10, .018, "#667477")
        for y in (-1.6, 1.6):
            self._box(door-side*.05, y, 0, .26, .18, 3.05, "#d5dad3")
            self._box(x-side*.78, y, 0, .19, .19, .96, "#e1b446")
            self._box(x-side*.78, y, .60, .205, .205, .17, "#343c41")
        self._box(x-side*.15, 0, 3.0, .3, 3.3, .17, "#667a7c")
        self._box(x-side*.17, 0, 2.55, .17, 1.35, .29, "#21494c")
        self._box(x-side*.13, -4.12, 0, .22, 1.23, 2.16, "#d2d6d2")
        self._box(x-side*.26, -4.12, .06, .05, 1.05, 1.98, "#4e6865")
        self._box(x-side*.29, -3.83, 1.015, .085, .35, .042, "#c2ccc6")
        self._box(x-side*.26, -4.12, 2.24, .14, 1.1, .25, "#237253")

    def _draw_overhead_sign(self, p, x, title, y):
        if self.inside:
            # Project a sign across the aisle and show the name from either direction.
            near_x = x + math.copysign(.04, self._eye[0] - x)
            self._paint_poly(p, [(near_x,y-1.45,2.78), (near_x,y+1.45,2.78),
                                 (near_x,y+1.45,3.27),(near_x,y-1.45,3.27)], "#21494c")
            self._text(p, (near_x,y,3.02), title.upper(), 13, "#ffffff", True)
        else:
            self._paint_poly(p, [(x-2.1,8,1.25),(x+2.1,8,1.25),
                                 (x+2.1,8,2.7),(x-2.1,8,2.7)], "#234b4e")
            self._text(p, (x,8,1.97), title.upper(), max(10, int(self._scale*.78)), "#ffffff", True)

    def _floor_material(self):
        brush = QBrush(QPixmap.fromImage(self._concrete))
        x, y = self._eye if self.inside else (0.0, 0.0)
        right = (self._cy * 4, self._sy * 4)
        forward = (-self._sy * 4, self._cy * 4)
        if self.inside:
            x += forward[0] - right[0]/2
            y += forward[1] - right[1]/2
        tile = QPolygonF([self._project(x + u*right[0] + v*forward[0],
                                        y + u*right[1] + v*forward[1])[0]
                          for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))])
        transform = QTransform()
        square = QPolygonF([QPointF(0,0), QPointF(128,0), QPointF(128,128), QPointF(0,128)])
        if QTransform.quadToQuad(square, tile, transform):
            brush.setTransform(transform)
        return brush

    def _render(self):
        self._camera()
        canvas = QPixmap(self.size())
        canvas.fill(QColor("#D8E4DF"))
        p = QPainter(canvas)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QLinearGradient(0,0,0,self.height())
        bg.setColorAt(0,QColor("#D8E4DF"))
        bg.setColorAt(1,QColor("#F5F4F0"))
        p.fillRect(canvas.rect(),bg)
        if not self.length:
            p.setFont(QFont(self._label_font, 11))
            p.setPen(QColor("#465E52"))
            p.drawText(canvas.rect(),Qt.AlignmentFlag.AlignCenter,"Chưa có dữ liệu bãi xe")
            p.end()
            return canvas
        self._faces = []
        w = self.length+2.6
        front = self._front_wall()
        back = 8.5
        floor = self._rect(0,(front+back)/2,w,back-front)
        if self.inside:
            self._draw_room(p, w, front, back)
        else:
            for index, corner in enumerate(floor):
                following = floor[(index+1) % len(floor)]
                self._paint_poly(p, [corner, following, (*following[:2],-.28), (*corner[:2],-.28)], "#748180")
        self._paint_poly(p, floor, self._floor_material(), "#677374")
        self._paint_poly(p,self._rect(0,0,w-1,5.1),QColor(91,104,108,43))
        # Expansion joints and diffuse bands of light across the polished concrete.
        for x in range(-int(w/2)+1,int(w/2),4):
            self._paint_poly(p,self._rect(x,(front+back)/2,.032,back-front),QColor(61,70,67,95))
        for y in (-6,-2,2,6):
            self._paint_poly(p,self._rect(0,y,w,.025),QColor(67,76,76,70))
        for y in (-2.55,2.55):
            self._paint_poly(p,self._rect(0,y,w-.7,.10),"#e4b149")
        for x in range(-int(w/2)+2,int(w/2),5):
            self._paint_poly(p,self._rect(x,0,1.5,.09),"#e8e4cb")
        if self.inside:
            for edge in (-1, 1):
                x = edge * (w/2 - 1.55)
                for y in (-1.8, -1.2, -.6, 0, .6, 1.2, 1.8):
                    self._paint_poly(p, self._rect(x, y, .72, .28), "#eceee3")
        for left,width,title in self.sections:
            x=left+width/2
            for lx in (left+width*.23,left+width*.78):
                for breadth,alpha in ((1.4,12),(.65,16),(.25,27)):
                    self._paint_poly(p,self._rect(lx,-.12,breadth,4.65),QColor(255,249,217,alpha))
            self._paint_poly(p,[(x-1.5,-.27,0),(x+.25,-.27,0),(x+.25,-.72,0),(x+1.55,0,0),
                                (x+.25,.72,0),(x+.25,.27,0),(x-1.5,.27,0)],"#efd16c")
            # Rear retaining wall with safety stripe, overhead service pipe and strip lights.
            if not self.inside:
                self._box(x,8.35,0,width,.24,.85,"#8c9695")
                self._box(x,8.35,.85,width,.24,.19,"#e3b456")
                self._box(x,8.35,1.04,width,.24,2.42,"#d7d7cf")
            self._box(x,7.72,2.84,width,.17,.17,"#9c4637")
            self._box(x,8.15,3.47,width,.45,.14,"#697574")
            # Cut away the roof over the circulation lane; keep its rear ductwork visible.
            self._box(x,7.08,3.56,width,.56,.32,"#a6b0ae")
            for duct_joint in range(1, int(width), 3):
                self._box(left+duct_joint,7.08,3.54,.055,.60,.37,"#778786")
            for lx in (left+width*.23,left+width*.78):
                self._box(lx,7.5,3.36,2.25,.25,.12,"#626e6e")
                self._box(lx,7.46,3.49,2.14,.18,.04,"#fffbe1")
                self._box(lx,7.78,2.78,.13,.36,.32,"#a39c92")
            for py in (7.15,-7.25):
                px=left+.18
                self._shadow(p,px,py,.70,.88)
                self._pillar(px,py)
        for i,(x,y,code,state) in enumerate(self.bays):
            front_edge = y - math.copysign(2.43,y)
            color = STATUS.get(state, STATUS["trong"])
            reserved_empty = code in self.registered_bays and state in ("trong", "da_phan_cho")
            if reserved_empty:
                color = REGISTERED_SLOT_COLOR
                fill = QColor(color)
                fill.setAlpha(60)
                self._paint_poly(p, self._rect(x, y, 2.56, 4.90), fill, color, 1.6)
            else:
                self._paint_poly(p, self._rect(x, y, 2.56, 4.90), QColor(255, 255, 250, 15), "#e4e4d6", 1.1)
                if code in self.registered_bays:
                    self._paint_poly(p, self._rect(x + .95, front_edge, .48, .48), REGISTERED_SLOT_COLOR)
            self._paint_poly(p, self._rect(x, front_edge, 1.26, .23), color)
            if self.inside:
                light = "#e26353" if state in ("dang_co_xe", "ngung_su_dung") else "#61dc9d"
                if reserved_empty:
                    light = "#82b5ff"
                self._box(x, front_edge, 3.10, .09, .09, .26, "#525e60")
                self._box(x, front_edge, 3.02, .20, .19, .12, light)
            self._box(x,y+math.copysign(1.97,y),0,1.42,.20,.12,"#676e69")
            if state=="dang_co_xe":
                self._shadow(p,x,y,1.88,4.03)
                draw_car(self._face, self._solid, x, y, i)
            elif state=="ngung_su_dung":
                self._box(x,y,.05,1.92,.32,.50,"#be6c5b")
        for x,width,zone in self.motor_areas:
            self._paint_poly(p,self._rect(x,-11,width-.48,3.65),"#adb5b2","#edf0dd")
            for j in range(1,int(width)):
                self._paint_poly(p,self._rect(x-width/2+j,-11,.035,2.8),"#e5e8d9")
            used = int(zone.get("so_xe_dang_gui") or 0)
            state = "dang_co_xe" if used else "trong"
            if zone.get("trang_thai_khu_vuc") == "ngung_su_dung":
                state = "ngung_su_dung"
            self._paint_poly(p,self._rect(x,-9.25,width-.55,.16),STATUS[state])
            for i in range(min(used, max(0, int(width)-1))):
                self._scooter(x-width/2+1+i, -11.5)
            if not self.inside:
                self._box(x,-10.1,.05,min(width-.6,9),1.05,.2,"#536967")
        for _,poly,color in sorted(self._faces,key=lambda face:face[0],reverse=True):
            p.setPen(Qt.PenStyle.NoPen)
            bounds=poly.boundingRect()
            material=QLinearGradient(bounds.topLeft(),bounds.bottomRight())
            material.setColorAt(0,color.lighter(108))
            material.setColorAt(1,color.darker(109))
            p.setBrush(material)
            p.drawPolygon(poly)
        label_size=max(9,min(14,int(self._scale*.72)))
        for left,width,title in self.sections:
            x=left+width/2
            self._draw_overhead_sign(p, x, title, 0)
        for x,y,code,state in self.bays:
            pos=(x,y-math.copysign(2.99,y),.02)
            self._text(p,pos,code,label_size,"#263538",True)
        for x,width,zone in self.motor_areas:
            used, capacity = zone.get("so_xe_dang_gui", 0), zone.get("tong_so_cho", 0)
            suffix = "Ngừng dùng" if zone.get("trang_thai_khu_vuc") == "ngung_su_dung" else f"{used}/{capacity}"
            title = f"{zone['ten_khu_vuc']} · {suffix}"
            if self.inside:
                y = front + .06
                self._paint_poly(p, [(x-2.7,y,1.93),(x+2.7,y,1.93),(x+2.7,y,2.91),(x-2.7,y,2.91)], "#234b4e")
                self._text(p, (x,y,2.43), title, 16, "#ffffff", True)
            else:
                self._text(p,(x,-10.1,.34),title,label_size,"#ffffff",True)
        if self.inside:
            for edge in (-1, 1):
                self._text(p, (edge*(w/2-.27),0,2.68), "LỐI RA", 14, "#d6ffe7", True)
                self._text(p, (edge*(w/2-.34),-4.12,2.36), "THOÁT HIỂM", 12, "#f1fff7", True)
        p.end()
        return canvas

    def paintEvent(self,event):
        if self._cache is None:
            self._cache = self._render()
        p = QPainter(self)
        p.drawPixmap(0,0,self._cache)
        if self._target in self.targets:
            x,y,hw,hd = self.targets[self._target]
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            bright = self._pulse_step%2 == 0
            self._paint_poly(p,self._rect(x,y,2*hw,2*hd,.04),
                             QColor(217,176,97,78 if bright else 22),"#D9B061" if bright else "#1F6F54",3)
            point, depth = self._project(x,y,0.76 if self.inside else 1.5)
            if depth < NEAR_CLIP or not self.rect().contains(point.toPoint()):
                p.end()
                return
            p.setPen(QPen(QColor("#1F6F54"),2))
            p.drawLine(point,point-QPointF(0,21))
            font=QFont(self._label_font)
            font.setPixelSize(13)
            font.setBold(True)
            p.setFont(font)
            width=p.fontMetrics().horizontalAdvance(self._focus_label)+22
            rect=QRectF(point.x()-width/2,point.y()-47,width,27)
            p.setBrush(QColor("#1F6F54"))
            p.drawRoundedRect(rect,6,6)
            p.setPen(Qt.GlobalColor.white)
            p.drawText(rect,Qt.AlignmentFlag.AlignCenter,self._focus_label)
        p.end()

    def resizeEvent(self,event):
        self.viewfinder.move(self.width() - self.viewfinder.width() - 12, 12)
        self._invalidate()
        super().resizeEvent(event)

    def mousePressEvent(self,event):
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self._previous=event.position()
        self._press_position = event.position()
        self._dragged = False
        self._drag_button=event.button()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self,event):
        delta=event.position()-self._previous
        self._previous=event.position()
        self._dragged |= (event.position() - self._press_position).manhattanLength() >= QApplication.startDragDistance()
        if self._drag_button == Qt.MouseButton.LeftButton:
            self._yaw = (self._yaw + delta.x() * (.30 if self.inside else .42)) % 360
            low, high = (-65, 65) if self.inside else (24, 89)
            self._pitch = max(low, min(high, self._pitch + delta.y() * .27))
        elif self._drag_button in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            if self.inside:
                self._walk(-delta.y() * .025, delta.x() * .025)
            else:
                self._pan += delta
        else:
            return
        self._invalidate()

    def mouseReleaseEvent(self,event):
        clicked = (self._drag_button == event.button() == Qt.MouseButton.LeftButton
                   and not self._dragged
                   and (event.position() - self._press_position).manhattanLength() < QApplication.startDragDistance())
        self._drag_button=Qt.MouseButton.NoButton
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if clicked and not self.inside:
            self._camera()
            for x, y, code, _ in self.bays:
                footprint = self._polygon(self._rect(x, y, 2.56, 4.90))
                if footprint.containsPoint(event.position(), Qt.FillRule.OddEvenFill):
                    self.slot_clicked.emit(code)
                    break

    def wheelEvent(self,event):
        steps = event.angleDelta().y() / 120
        if self.inside:
            self._walk(steps * .95, 0)
        else:
            self._zoom = max(.5, min(4.5, self._zoom * 1.15**steps))
        self._invalidate()
        event.accept()

    def keyPressEvent(self, event):
        movement = {
            Qt.Key.Key_W: (1, 0), Qt.Key.Key_Up: (1, 0),
            Qt.Key.Key_S: (-1, 0), Qt.Key.Key_Down: (-1, 0),
            Qt.Key.Key_A: (0, -1), Qt.Key.Key_Left: (0, -1),
            Qt.Key.Key_D: (0, 1), Qt.Key.Key_Right: (0, 1),
        }.get(event.key())
        if not self.inside or movement is None:
            super().keyPressEvent(event)
            return
        self._walk(movement[0] * .7, movement[1] * .7)
        self._invalidate()
        event.accept()

    def _front_wall(self):
        return -13.5 if self.motor_areas else -8.6

    def _walk(self, forward, sideways):
        yaw = math.radians(self._yaw)
        dx = -math.sin(yaw) * forward + math.cos(yaw) * sideways
        dy = math.cos(yaw) * forward + math.sin(yaw) * sideways
        x, y = self._eye
        edges = self.length / 2 + .75
        new_x = max(-edges, min(edges, x + dx))
        new_y = max(self._front_wall() + .45, min(7.85, y + dy))
        if not any(abs(new_x - bx) < 1.2 and abs(new_y - by) < 2.25
                   for bx, by, _, state in self.bays if state == "dang_co_xe"):
            self._eye = (new_x, new_y)
