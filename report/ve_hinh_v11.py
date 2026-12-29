"""Vẽ hình mới cho Mục 1.4 báo cáo V11 theo đúng phong cách bộ hình hinh_v5."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).parent
OUT = ROOT / "hinh_v5"
plt.rcParams.update({
    "font.family": "Arial", "font.size": 9.5, "savefig.dpi": 200, "savefig.bbox": "tight",
})
T, A, INK = "#d9591c", "#257de0", "#1c1c1c"
CT, CA, CN, CX = "#fdeee6", "#eaf2fc", "#f5f5f5", "#e8f5ee"


def box(ax, x, y, w, h, t, fc=CN, ec="#777", fs=8.0, b=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.08", fc=fc, ec=ec, lw=1.1))
    ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=fs, color=INK,
            fontweight="bold" if b else "normal", linespacing=1.28)


def arr(ax, x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>", color="#555", lw=1.1, shrinkA=0, shrinkB=0))


W_CANVAS = 15.6
fig, ax = plt.subplots(figsize=(7.4, 3.35))
ax.set_xlim(-0.1, W_CANVAS + 0.1)
ax.set_ylim(0.15, 6.8)
ax.axis("off")


def draw_row(y, title, col, items):
    ax.text(0, y + 1.68, title, fontsize=9.1, fontweight="bold", color=col)
    widths = [1.95, 3.25, 3.25, 3.40, 2.15]
    gap = (W_CANVAS - sum(widths)) / (len(widths) - 1)
    x = 0.0
    for i, ((txt, fc, ec), w) in enumerate(zip(items, widths)):
        box(ax, x, y, w, 1.48, txt, fc, ec, 8.0)
        if i < len(items) - 1:
            arr(ax, x + w + 0.04, y + 0.74, x + w + gap - 0.04, y + 0.74)
        x += w + gap


draw_row(4.55, "Kiểu 1: Chạy trên máy (dữ liệu ở lại thiết bị, dùng được khi mất mạng)", A, [
    ("Đầu vào\n(ảnh chụp,\ntiếng nói)", CN, "#888"),
    ("Đóng gói mô hình\ntrong bộ cài\n(Dung lượng, APK)", CA, A),
    ("Nạp mô hình\nvà giữ vùng đệm\n(RAM TB, tối đa)", CA, A),
    ("Lặp phép tính trên\nnhân lớn, nhân nhỏ\n(Thời gian CPU × số lần)", CA, A),
    ("Kết quả\ntrả về ngay\ntrên máy", CX, "#2f8f5b"),
])

ax.plot([0, W_CANVAS], [4.12, 4.12], color="#cccccc", lw=0.8, ls=":")

draw_row(1.75, "Kiểu 2: Gọi qua mạng (dùng được mô hình lớn trên máy chủ đám mây)", T, [
    ("Đầu vào\n(câu hỏi,\nlệnh thu chi)", CN, "#888"),
    ("Gửi dữ liệu\nra khỏi điện thoại\n(Rời máy, cần mạng)", CT, T),
    ("Trao đổi qua mạng\nnhiều lượt nối tiếp\n(Độ trễ × số lượt gọi)", CT, T),
    ("Mô hình ngôn ngữ lớn\nxử lý văn bản\n(Chi phí theo token)", CT, T),
    ("Câu trả lời\ntrả về\nứng dụng", CN, "#888"),
])

ax.text(W_CANVAS / 2, 0.72, "Các ô tô màu là nơi phát sinh chi phí tài nguyên cần đo; tổng chi phí = số lần suy luận × chi phí mỗi lần.",
        ha="center", fontsize=8.3, style="italic", color="#444")

fig.savefig(OUT / "h1_4_chi_phi.png")
plt.close(fig)
print("Saved polished h1_4_chi_phi.png")
