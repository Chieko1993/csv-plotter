# クイックスタートの画面写真を撮る（架空のサンプルデータだけを使う）。
# 使い方: python scripts/quickstart/shots.py → node scripts/quickstart/pdf.js
import os, sys, shutil, json, tempfile
os.environ["QT_QPA_PLATFORM"]="offscreen"
sys.path.insert(0,'/home/user/csv-plotter')
cfg=tempfile.mkdtemp(); os.environ["APPDATA"]=cfg
os.makedirs(f"{cfg}/csv-plotter",exist_ok=True)
json.dump({"font_family":"Noto Sans CJK JP"},open(f"{cfg}/csv-plotter/settings.json","w"))
shutil.copy("/home/user/csv-plotter/samples/sample_timeseries.csv","/tmp/qs/sample_timeseries.csv")
import warnings; warnings.filterwarnings("ignore")
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtGui import QFont
app=QApplication([]); app.setFont(QFont("Noto Sans CJK JP",9))
for n in ("critical","warning","information","question"):
    setattr(QMessageBox, n, staticmethod(lambda *a, _n=n, **k: print("DIALOG", _n, a[1:3]) or QMessageBox.No))
import faulthandler; faulthandler.dump_traceback_later(120, exit=True)
from csv_plotter.app import setup_style; setup_style()
from csv_plotter.ui.main_window import MainWindow
from csv_plotter.multi import Layer
w=MainWindow(); w.resize(1366,768); w.show(); app.processEvents()
def shot(name, widget=None):
    app.processEvents(); (widget or w).grab().save(f"/tmp/qs/{name}.png"); print("shot",name)
src=w.load("/tmp/qs/sample_timeseries.csv"); app.processEvents()
w.tabs.setCurrentWidget(w.data_page); shot("01_data")
np_=w.node_page; w.tabs.setCurrentWidget(np_)
np_.scene.select(src)
qa=np_.add_node("query",{"expr":"`装置` == 'A'"}); np_.state.graph.nodes[qa].name="装置A"
ip=np_.add_node("interpolate",{"method":"linear"})
cl=np_.add_node("query",{"expr":"`温度_C` < 40"}); np_.state.graph.nodes[cl].name="飛び値を除く"
rs=np_.add_node("resample",{"on":"日時","rule":"1min","func":"mean"}); np_.state.graph.nodes[rs].name="1分平均"
np_.scene.select(src)
qb=np_.add_node("query",{"expr":"`装置` == 'B'"}); np_.state.graph.nodes[qb].name="装置B"
np_.reload_graph(); app.processEvents()
np_.view.fit_all() if hasattr(np_.view,"fit_all") else None
np_.scene.select(rs); app.processEvents(); shot("02_nodes")
np_.scene.select(qa); app.processEvents(); shot("03_query")
np_.show_example("resample"); app.processEvents(); shot("04_example", np_._example_dlg); np_._example_dlg.close()
gp=w.graph_page; w.tabs.setCurrentWidget(gp)
gp.combo.set_id(qa); gp._load_source()
gp.kind.setCurrentIndex(gp.kind.findData("line")); app.processEvents()
gp.rebuild_options(override={"x":"日時","ys":["温度_C"],"date_format":"時刻のみ"}); gp.draw(); shot("05a_raw")
gp.combo.set_id(cl); gp._load_source()
gp.rebuild_options(override={"x":"日時","ys":["温度_C"],"date_format":"時刻のみ"}); gp.draw(); shot("05_trend")
gp.rebuild_options(override={"x":"日時","ys":["温度_C"],"ys2":["流量_L_min"],"date_format":"時刻のみ"}); gp.draw(); shot("06_trend2")
gp.combo.set_id(src); gp._load_source()
gp.rebuild_options(override={"x":"日時","ys":["温度_C"],"hue":"装置","date_format":"時刻のみ","draw_style":"点だけ","ys2":[]}); gp.draw(); shot("07_trend_hue")
gp.combo.set_id(cl); gp._load_source()
gp.kind.setCurrentIndex(gp.kind.findData("scatter")); app.processEvents()
gp.rebuild_options(override={"x":"温度_C","y":"圧力_kPa","cmap_col":"日時"}); gp.draw(); shot("08_scatter_cmap")
gp.kind.setCurrentIndex(gp.kind.findData("heatmap")); app.processEvents()
gp.rebuild_options(override={"cols":["温度_C","圧力_kPa","流量_L_min"]}); gp.draw(); shot("09_heatmap")
mp=w.multi_page; w.tabs.setCurrentWidget(mp)
mp.kind.setCurrentIndex(mp.kind.findData("line")); app.processEvents()
mp.layers=[Layer(node=cl,x="日時",y="温度_C",label="装置A",marker="なし"),Layer(node=qb,x="日時",y="温度_C",label="装置B",marker="なし")]
mp._fill_table(); mp.draw(); shot("10_multi")
w.dirty=False
# PDF を軽くするため、写真は JPEG にして HTML もそちらを指すようにする
from PIL import Image
import glob, re
for f in glob.glob("/tmp/qs/*.png"):
    Image.open(f).convert("RGB").save(f[:-4] + ".jpg", quality=82, optimize=True)
html = open("/home/user/csv-plotter/scripts/quickstart/quickstart.html", encoding="utf-8").read()
open("/tmp/qs/quickstart.html", "w", encoding="utf-8").write(re.sub(r'src="([^"]+)\.png"', r'src="\1.jpg"', html))
print("jpeg ok")
