"""ノードエディタ（箱を線でつなぐデータ処理画面）。

- 左のパレットからダブルクリック / ドラッグでノードを追加
  （ノードを選んだ状態で追加すると、自動でつながる）
- 出力 ● から入力 ● へドラッグしてつなぐ
- Delete キーで選んだノード / 線を削除
- ホイールで拡大縮小、中ボタン（またはスペース+ドラッグ）で移動
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath,
                           QPainterPathStroker, QPen)
from PySide6.QtWidgets import (QGraphicsItem, QGraphicsObject, QGraphicsPathItem,
                               QGraphicsScene, QGraphicsView)

from csv_plotter import ops
from csv_plotter.graph.model import READ_CSV, Graph, GraphError

W, H = 210, 64
LABEL_W = 96   # 入力が2つあるノードの「left / right」などの名前の幅の目安
HEAD = 26
PORT_R = 7
CAT_COLORS = {
    READ_CSV: "#4c72b0",
    "行の抽出・並べ替え": "#55a868",
    "列の操作": "#8172b2",
    "欠損値・重複": "#ccb974",
    "集計": "#c44e52",
    "変形": "#64b5cd",
    "計算・窓関数": "#da8bc3",
    "結合": "#937860",
    "自由記述": "#8c8c8c",
}


def node_color(key: str) -> QColor:
    if key == READ_CSV:
        return QColor(CAT_COLORS[READ_CSV])
    return QColor(CAT_COLORS.get(ops.get(key).category, "#8c8c8c"))


MIN_FIT_SCALE = 0.6  # 「全体を表示」でもこれより小さくしない


class PortItem(QGraphicsItem):
    def __init__(self, node: "NodeItem", is_output: bool, index: int, label: str = ""):
        super().__init__(node)
        self.node, self.is_output, self.index, self.label = node, is_output, index, label
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CrossCursor)
        self._hover = False

    def boundingRect(self):
        return QRectF(-PORT_R - 2, -PORT_R - 2, 2 * PORT_R + 4, 2 * PORT_R + 4)

    def paint(self, p: QPainter, *_):
        p.setPen(QPen(QColor("#333"), 1.2))
        p.setBrush(QColor("#ffd54f") if self._hover else QColor("#fff"))
        p.drawEllipse(QPointF(0, 0), PORT_R, PORT_R)

    def hoverEnterEvent(self, e):
        self._hover = True
        self.update()

    def hoverLeaveEvent(self, e):
        self._hover = False
        self.update()

    def center(self) -> QPointF:
        return self.scenePos()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.scene().start_drag(self)
            e.accept()


class EdgeItem(QGraphicsPathItem):
    def __init__(self, src: "NodeItem", dst: "NodeItem", port: int):
        super().__init__()
        self.src, self.dst, self.port = src, dst, port
        self.setZValue(-1)
        self.setFlag(QGraphicsItem.ItemIsSelectable)
        self.update_path()

    def update_path(self):
        a = self.src.out_port.center()
        b = self.dst.in_ports[self.port].center()
        self.setPath(bezier(a, b))

    def paint(self, p, opt, w=None):
        self.setPen(QPen(QColor("#e53935") if self.isSelected() else QColor("#555"), 2.2))
        super().paint(p, opt, w)

    def shape(self):
        s = QPainterPathStroker()
        s.setWidth(10)
        return s.createStroke(self.path())


def bezier(a: QPointF, b: QPointF) -> QPainterPath:
    path = QPainterPath(a)
    dx = max(40.0, abs(b.x() - a.x()) * 0.5)
    path.cubicTo(a + QPointF(dx, 0), b - QPointF(dx, 0), b)
    return path


class NodeItem(QGraphicsObject):
    def __init__(self, scene: "NodeScene", nid: int):
        super().__init__()
        self.nid = nid
        self._scene = scene
        n = scene.graph.nodes[nid]
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable |
                      QGraphicsItem.ItemSendsGeometryChanges)
        self.setPos(*n.pos)
        self.color = node_color(n.key)
        self.status = ""
        self.error = False
        names = (ops.get(n.key).input_names if n.n_inputs else ())
        # 横幅は名前に合わせる（Windows のフォントは幅が広いので、「名前  #999  (無効)」が
        # 必ず入る幅にする。最低 W）
        fm = QFontMetrics(self.fonts()[0])
        self.w = max(W, fm.horizontalAdvance(f"{n.key}  #999  (無効)") + 24)
        # 入力が2つ以上のノードは、入力の丸が離れるよう縦に長くする
        self.h = H if n.n_inputs <= 1 else HEAD + 24 * n.n_inputs + 10
        self.in_ports = []
        for i in range(n.n_inputs):
            # 入力が複数のときは見出しの下に並べる（見出しの文字と重ならないように）
            y = self.h / 2 if n.n_inputs == 1 else HEAD + 14 + 24 * i
            port = PortItem(self, False, i, names[i] if i < len(names) else "")
            port.setPos(0, y)
            self.in_ports.append(port)
        self.out_port = PortItem(self, True, 0)
        self.out_port.setPos(self.w, self.h / 2)
        self.setToolTip(self._tooltip())

    def refresh(self) -> None:
        """名前などが変わったとき。"""
        self.setToolTip(self._tooltip())
        self.update()

    def _tooltip(self) -> str:
        n = self._scene.graph.nodes[self.nid]
        if n.is_source:
            return (f"{n.name}\n" if n.name else "") + "read_csv: CSV を読み込む"
        cls = ops.get(n.key)
        head = f"{n.name}\n" if n.name else ""
        return f"{head}{cls.key}: {cls.summary}\nヘルプ: {cls.doc_url()}"

    NAME_H = 18   # 箱の上に名前を書く分の高さ

    def boundingRect(self):
        return QRectF(-2, -2 - self.NAME_H, max(self.w, 2 * W) + 4, self.h + 4 + self.NAME_H)

    def shape(self):
        """クリックの当たり判定は、見えている箱（と上の名前の文字）だけにする。

        boundingRect は名前の文字を描くために箱の右へ大きくはみ出している。
        shape を決めないと Qt は boundingRect 全体を当たり判定に使うので、
        箱の右の何もない所や、右隣のノードの上をクリックしても、このノードが選ばれてしまっていた。
        """
        path = QPainterPath()
        path.addRoundedRect(QRectF(-1, -1, self.w + 2, self.h + 2), 6, 6)
        n = self._scene.graph.nodes.get(self.nid)
        if n is not None and n.name:
            nf = self.fonts()[0]
            tw = min(QFontMetrics(nf).horizontalAdvance(n.name) + 6, max(self.w, 2 * W) - 4)
            path.addRect(QRectF(0, -self.NAME_H, tw, self.NAME_H))
        return path

    @staticmethod
    def title_text(n) -> str:
        return f"{n.key}  #{n.id}" + ("" if n.enabled else "  (無効)")

    @staticmethod
    def fonts() -> tuple[QFont, QFont, QFont]:
        title = QFont()
        title.setPixelSize(13)
        title.setBold(True)
        body = QFont()
        body.setPixelSize(12)
        small = QFont()
        small.setPixelSize(11)
        return title, body, small

    def paint(self, p: QPainter, *_):
        n = self._scene.graph.nodes.get(self.nid)
        if n is None:
            return
        W = self.w  # noqa: N806  このノードの横幅
        rect = QRectF(0, 0, W, self.h)
        border = QColor("#e53935") if self.error else (
            QColor("#1e88e5") if self.isSelected() else QColor("#444"))
        p.setPen(QPen(border, 2.5 if (self.isSelected() or self.error) else 1.2))
        p.setBrush(QBrush(QColor("#fafafa")))
        p.drawRoundedRect(rect, 6, 6)
        head = QRectF(0, 0, W, HEAD)
        p.setPen(Qt.NoPen)
        c = QColor(self.color)
        if not n.enabled:
            c = QColor("#bdbdbd")
        p.setBrush(c)
        p.drawRoundedRect(head, 6, 6)
        p.drawRect(QRectF(0, HEAD - 8, W, 8))   # 下側の角は四角に
        tf, bf, sf = self.fonts()
        # 文字は枠に収まらなければ「…」で切る（全文はツールチップ）
        p.setPen(QColor("white"))
        p.setFont(tf)
        head_r = head.adjusted(10, 0, -8, 0)
        p.drawText(head_r, Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(tf).elidedText(self.title_text(n), Qt.ElideRight,
                                               int(head_r.width())))
        if n.name:   # 付けた名前は箱の上に（箱の中の pandas 名はそのまま）
            nf = QFont(tf)
            nf.setPixelSize(13)
            p.setPen(QColor("#1a237e"))
            p.setFont(nf)
            p.drawText(QRectF(2, -self.NAME_H, max(W, 2 * 210) - 4, self.NAME_H - 2),
                       Qt.AlignBottom | Qt.AlignLeft,
                       QFontMetrics(nf).elidedText(n.name, Qt.ElideRight, max(W, 2 * 210) - 4))
        p.setPen(QColor("#b00") if self.error else QColor("#333"))
        p.setFont(bf)
        multi = len(self.in_ports) > 1
        # 入力が複数のときは、左側に入力名（left / right など）、その右に状態を書く
        body_r = QRectF(12 + (LABEL_W * 0.6 + 6 if multi else 0), HEAD + 2,
                        W - 20 - (LABEL_W * 0.6 + 6 if multi else 0), self.h - HEAD - 4)
        p.drawText(body_r, Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(bf).elidedText(self.status or self._summary(n), Qt.ElideRight,
                                               int(body_r.width())))
        if multi:
            p.setFont(sf)
            p.setPen(QColor("#666"))
            fm = QFontMetrics(sf)
            lw = int(LABEL_W * 0.6)
            for port in self.in_ports:
                if port.label:
                    r = QRectF(PORT_R + 4, port.y() - 8, lw, 16)
                    p.drawText(r, Qt.AlignVCenter | Qt.AlignLeft,
                               fm.elidedText(port.label, Qt.ElideRight, lw))

    @staticmethod
    def _summary(n) -> str:
        if n.is_source:
            import os
            return os.path.basename(n.opts.get("filepath_or_buffer") or "") or "(ファイル未選択)"
        if n.key == "query":
            return n.opts.get("expr") or "(条件なし)"
        return ""

    def set_status(self, text: str, error: bool = False):
        self.status, self.error = text, error
        self.update()

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            self._scene.graph.nodes[self.nid].pos = (self.pos().x(), self.pos().y())
            self._scene.update_edges(self.nid)
        return super().itemChange(change, value)


class NodeScene(QGraphicsScene):
    node_selected = Signal(object)    # node id または None
    graph_changed = Signal()
    message = Signal(str)

    def __init__(self, graph: Graph, parent=None):
        super().__init__(parent)
        self.graph = graph
        self.items_by_id: dict[int, NodeItem] = {}
        self.edges: list[EdgeItem] = []
        self._drag_port: PortItem | None = None
        self._drag_line: QGraphicsPathItem | None = None
        self.setSceneRect(-2000, -2000, 6000, 6000)
        self.selectionChanged.connect(self._on_selection)

    # ---------- 構築 ----------
    def set_graph(self, graph: Graph):
        self.graph = graph
        self.rebuild()

    def rebuild(self):
        sel = self.selected_node()
        self.blockSignals(True)
        self.clear()
        self.items_by_id.clear()
        self.edges.clear()
        for nid in self.graph.nodes:
            item = NodeItem(self, nid)
            self.addItem(item)
            self.items_by_id[nid] = item
        self.blockSignals(False)
        self._rebuild_edges()
        if sel in self.items_by_id:
            self.items_by_id[sel].setSelected(True)

    def _rebuild_edges(self):
        for e in self.edges:
            self.removeItem(e)
        self.edges = []
        for src, dst, port in self.graph.edges():
            if src in self.items_by_id and dst in self.items_by_id:
                e = EdgeItem(self.items_by_id[src], self.items_by_id[dst], port)
                self.addItem(e)
                self.edges.append(e)

    def update_edges(self, nid: int):
        for e in self.edges:
            if e.src.nid == nid or e.dst.nid == nid:
                e.update_path()

    # ---------- 操作 ----------
    def add_node(self, key: str, pos: QPointF | None = None, opts=None,
                 auto_connect: bool = True) -> int:
        sel = self.selected_node()
        if pos is None:
            if sel is not None:
                sp = self.items_by_id[sel].pos()
                pos = QPointF(sp.x() + self.items_by_id[sel].w + 60, sp.y())
                while any(abs(i.pos().x() - pos.x()) < 20 and abs(i.pos().y() - pos.y()) < 20
                          for i in self.items_by_id.values()):
                    pos += QPointF(0, H + 30)
            elif self.items_by_id:
                # 何も選んでいないときは、今あるノードの下の空いている所に置く（重ならないように）
                bottom = max(i.pos().y() for i in self.items_by_id.values())
                pos = QPointF(40, bottom + H + 40)
            else:
                pos = QPointF(40, 40)
        n = self.graph.add(key, opts, (pos.x(), pos.y()))
        item = NodeItem(self, n.id)
        self.addItem(item)
        self.items_by_id[n.id] = item
        if auto_connect and sel is not None and n.n_inputs:
            try:
                self.graph.connect(sel, n.id, 0)
            except GraphError:
                pass
        self._rebuild_edges()
        self.clearSelection()
        item.setSelected(True)
        self.graph_changed.emit()
        return n.id

    def delete_selected(self):
        changed = False
        for it in self.selectedItems():
            if isinstance(it, EdgeItem):
                self.graph.disconnect(it.dst.nid, it.port)
                changed = True
        for it in self.selectedItems():
            if isinstance(it, NodeItem):
                self.graph.remove(it.nid)
                self.items_by_id.pop(it.nid, None)
                self.removeItem(it)
                changed = True
        if changed:
            self._rebuild_edges()
            self.graph_changed.emit()

    def selected_node(self) -> int | None:
        for it in self.selectedItems():
            if isinstance(it, NodeItem):
                return it.nid
        return None

    def select(self, nid: int):
        if nid in self.items_by_id:
            self.clearSelection()
            self.items_by_id[nid].setSelected(True)

    def _on_selection(self):
        self.node_selected.emit(self.selected_node())

    # ---------- 線をつなぐドラッグ ----------
    def start_drag(self, port: PortItem):
        if not port.is_output:
            # 入力側からドラッグ → 既存の線を外して付け替え
            n = self.graph.nodes[port.node.nid]
            src = n.inputs[port.index]
            if src is None:
                self._drag_port = port
            else:
                self.graph.disconnect(n.id, port.index)
                self._rebuild_edges()
                self.graph_changed.emit()
                self._drag_port = self.items_by_id[src].out_port
        else:
            self._drag_port = port
        self._drag_line = QGraphicsPathItem()
        self._drag_line.setPen(QPen(QColor("#1e88e5"), 2, Qt.DashLine))
        self.addItem(self._drag_line)

    def mouseMoveEvent(self, e):
        if self._drag_port is not None and self._drag_line is not None:
            a, b = self._drag_port.center(), e.scenePos()
            if not self._drag_port.is_output:
                a, b = b, a
            self._drag_line.setPath(bezier(a, b))
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag_port is not None:
            target = next((i for i in self.items(e.scenePos()) if isinstance(i, PortItem)), None)
            start = self._drag_port
            self.removeItem(self._drag_line)
            self._drag_port = self._drag_line = None
            if target is not None and target.is_output != start.is_output:
                out, inp = (start, target) if start.is_output else (target, start)
                try:
                    self.graph.connect(out.node.nid, inp.node.nid, inp.index)
                    self._rebuild_edges()
                    self.graph_changed.emit()
                except GraphError as err:
                    self.message.emit(str(err))
            return
        super().mouseReleaseEvent(e)


class NodeView(QGraphicsView):
    def __init__(self, scene: NodeScene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setAcceptDrops(True)
        self._pan = None
        self.centerOn(300, 150)

    def wheelEvent(self, e):
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        self.scale(f, f)

    def mousePressEvent(self, e):
        if e.button() == Qt.MiddleButton:
            self._pan = e.position()
            self.setCursor(Qt.ClosedHandCursor)
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._pan is not None:
            d = e.position() - self._pan
            self._pan = e.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y()))
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._pan is not None and e.button() == Qt.MiddleButton:
            self._pan = None
            self.unsetCursor()
            return
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.scene().delete_selected()
            return
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.setDragMode(QGraphicsView.ScrollHandDrag)
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.setDragMode(QGraphicsView.RubberBandDrag)
        super().keyReleaseEvent(e)

    # パレットからのドラッグ&ドロップ
    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat("application/x-csvplotter-node"):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat("application/x-csvplotter-node"):
            e.acceptProposedAction()

    def dropEvent(self, e):
        key = bytes(e.mimeData().data("application/x-csvplotter-node")).decode()
        pos = self.mapToScene(e.position().toPoint())
        self.scene().add_node(key, QPointF(pos.x() - W / 2, pos.y() - H / 2))
        e.acceptProposedAction()

    def fit(self):
        r = self.scene().itemsBoundingRect()
        if not r.isEmpty():
            self.fitInView(r.adjusted(-60, -60, 60, 60), Qt.KeepAspectRatio)
            if self.transform().m11() > 1.2:
                self.resetTransform()
                self.centerOn(r.center())
            elif self.transform().m11() < MIN_FIT_SCALE:
                # 小さくしすぎると文字が読めないので、読める大きさで止めて
                # 選んでいるノード（なければ左上）を表示する
                self.resetTransform()
                self.scale(MIN_FIT_SCALE, MIN_FIT_SCALE)
                sel = [i for i in self.scene().selectedItems() if isinstance(i, NodeItem)]
                if sel:
                    self.centerOn(sel[0])
                else:
                    vw = self.viewport().width() / MIN_FIT_SCALE / 2
                    vh = self.viewport().height() / MIN_FIT_SCALE / 2
                    self.centerOn(r.left() + vw - 40, r.top() + vh - 40)
