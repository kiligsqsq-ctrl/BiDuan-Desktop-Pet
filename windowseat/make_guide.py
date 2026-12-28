"""Create the printable Chinese guide from the isolated GUI test screenshots."""

from pathlib import Path

from app_version import VERSION
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

HERE = Path(__file__).resolve().parent
SHOTS = HERE.parent / "artifacts" / "station"
W, H = 600, 830
INK, MUTED, ROSE, GREEN = "#372E42", "#686174", "#B42E56", "#11695E"
for key, font in [("Body", "msyh"), ("Strong", "msyhbd")]:
    pdfmetrics.registerFont(TTFont(key, "C:/Windows/Fonts/" + font + ".ttc"))
doc = Canvas(str(HERE / "guide.pdf"), pagesize=(W, H), pageCompression=1)
doc.setTitle("彼端桌宠  |  窗边使用说明")
doc.setAuthor("彼端")


def put(x, y, msg, size=11, color=INK, bold=False, max_width=None):
    face = "Strong" if bold else "Body"
    width = pdfmetrics.stringWidth(msg, face, size)
    if x + width > W - 32 or (max_width and width > max_width):
        raise ValueError(f"{msg}: {width}")
    doc.setFillColor(HexColor(color))
    doc.setFont(face, size)
    doc.drawString(x, H - y, msg)


def rule(y):
    doc.setStrokeColor(HexColor("#EBDDE2"))
    doc.setLineWidth(0.8)
    doc.line(34, H - y, W - 34, H - y)


def start(page, title, lead):
    doc.setFillColor(HexColor("#FFFCFA"))
    doc.rect(0, 0, W, H, fill=1, stroke=0)
    logo = HERE.parent / "assets" / "branding" / "biduan-window-256.png"
    doc.drawImage(str(logo), 34, H - 44, 23, 23, mask="auto")
    put(64, 39, "彼端  ·  窗边", 14, ROSE, True)
    put(439, 39, "使用说明    /    0" + str(page) + "   共 4 页", 10, MUTED)
    rule(54)
    put(34, 92, title, 24, INK, True)
    put(34, 118, lead, 11.5, MUTED)
    rule(781)
    put(34, 802, f"Windows 10 / 11   ·   64 位      |      {VERSION}", 9.5, MUTED)
    put(396, 802, "再次查看：偏好  >  使用说明", 10, ROSE)


def shot(name, x, top, width=229):
    height = width * 722 / 584
    doc.drawImage(
        str(SHOTS / (name + ".png")),
        x,
        H - top - height,
        width,
        height,
        preserveAspectRatio=True,
        anchor="n",
        mask="auto",
    )


def point(y, title, *lines, x=286, color=ROSE, width=279):
    put(x, y, title, 14, color, True, width)
    for i, t in enumerate(lines):
        put(x, y + 22 + i * 18, t, 10.7, INK, False, width)


start(
    1,
    "先让它住在你的桌面上",
    "目前内置小福猩和小粉猩系列。一个人可以离线使用，想分享近况时再配对。",
)
shot("screen0", 34, 144)
point(
    165,
    "01   安装到这台电脑",
    "升级前，从任务栏右下角的托盘退出旧版。双击",
    "安装包，按向导完成安装。无需另装运行环境。",
)
point(
    254,
    "02   选一只陪你",
    "在小窝里选小福猩或小粉猩。点一下头部或身体，",
    "它会有不同反应。按住拖动，松手就留在新位置。",
    "鼠标停在它身上滚动，可以调整大小。",
)
point(
    361,
    "03   收起窗口，留下桌宠",
    "点右上角的关闭键只会收起小窝。双击桌宠就能",
    "回来。右键点它，或打开右下角的托盘菜单。",
)
rule(444)
shot("screen1", 34, 463)
point(
    488,
    "动作册里有 520 段原片",
    "点“全部 520 个”看完整动作册，或点“精选”",
    "按角色和近况筛选。可以搜文件名、输入页码。",
    "“带到小窝”只作预览，点“送出”才会发信。",
    color=GREEN,
)
point(
    592,
    "添加自己的动图",
    "“导入 GIF”会保存副本，每次最多 100 个。",
    "大批量用“文件夹”添加，最多索引 5 万个，",
    "不复制、不上传。文件移动后可重新扫描。",
    color=GREEN,
)
point(
    699,
    "定制待机、拖动和近况",
    "先选角色，再点动作册的图钉指定动作。",
    "在“偏好”可还原动作、找回桌宠或退出彼端。",
    color=GREEN,
)
doc.showPage()

start(
    2,
    "两台电脑，连到同一扇窗",
    "两人可在不同网络。默认通过公共中继 ntfy.sh 传递密文，不用自己租服务器。建议都装新版。",
)
shot("screen4", 34, 144)
point(
    162,
    "01   其中一人发起邀请",
    "点“邀请另一半”，填好昵称，确认中继地址并",
    "勾选同意。点“生成一次性邀请”，复制完整的",
    "BD1 邀请码，私下发给对方。15 分钟内有效。",
)
point(
    264,
    "02   另一人加入",
    "同样点“邀请另一半”，切换到“我有邀请码”。",
    "粘贴完整邀请码，确认中继后点“加入配对”。",
)
point(
    350,
    "03   双方都要确认",
    "用平时的联系渠道核对两边的 8 位数字。",
    "完全相同，双方再点“数字相同，确认配对”。",
    "不同就取消，换一个新邀请。不要公开邀请码。",
)
rule(444)
shot("mail-open", 34, 463)
point(
    484,
    "送出一个抱抱",
    "在小窝里选“抱抱”，写好附言后点“送出抱抱”。",
    "只想发文字也可以在信箱写，最多 420 字。",
    "只传动作编号。1.0 版会把新动作显示为来信。",
    color=GREEN,
)
point(
    589,
    "拆信、重播和回抱",
    "收到来信时，点桌宠旁的小信封，或从信箱打开。",
    "点“再播一次”重看，点“回个抱抱”回应对方。",
    "每封信只回抱一次。附言不浮在桌面上。",
    color=GREEN,
)
point(
    696,
    "怎样知道送到了？",
    "中继在线不代表对方在线。“已交中继”还在",
    "路上；“设备已收”表示送到，不代表已读。",
    color=GREEN,
)
doc.showPage()

start(
    3,
    "让桌宠跟随你，或跟随对方",
    "角色和近况分开选。你可以保留桌面上的小粉猩，让它演出另一半主动分享的近况。",
)
shot("update-settings", 34, 144)
point(
    165,
    "只看自己的近况",
    "“偏好”里选“我的状态”，回小窝点“选个近况”。",
    "11 类近况默认循环到手动结束，也可设为 1 小时。",
    "同类动作每 10 秒、30 秒、60 秒或 5 分钟轮换。",
)
point(
    268,
    "想看对方的近况",
    "配对后，对方先去“两个人”打开近况分享，再",
    "主动选一次近况。你在“偏好”选“对方状态”。",
    "分享限 1 小时。未分享、过期或离线时会待机。",
)
point(
    369,
    "收信时让它动一下",
    "在偏好勾选“收到新动作时，在桌面播放一次”。",
    "打开安静陪伴或隐藏桌宠时，来信仍会留在信箱。",
)
rule(444)
point(
    475,
    "近况没动，或动作不合适？",
    "先检查“安静陪伴”和“桌面跟随”。点按、试播或拖动结束后，桌宠会回到原来的近况。",
    "小粉猩的洗澡、上厕所借用吹头发和门开合的双人原片。用图钉可换成你自己的动图。",
    "本机 GIF 限 12 MiB、2 到 140 帧、长边 1280 像素以内，各帧总像素不超过 6500 万。",
    x=34,
    color=GREEN,
    width=532,
)
point(
    581,
    "配对卡住或消息没送达？",
    "双方确认系统时间正确、程序正在运行、联网未暂停，都能连接同一中继，再点“重新连接”。",
    "公共服务有访问和用量限制。专用服务地址以 /pair 结尾，每个邀请只接入两台设备。",
    "未送达的信会保存在本机，运行时最多自动重试 7 天，之后显示“未确认”。",
    x=34,
    color=GREEN,
    width=532,
)
point(
    687,
    "隐私和解除配对",
    "昵称、附言、动作编号和近况在本机加密后发送。中继可见 IP、时间和随机频道，可能暂存密文。",
    "在“两个人”里可暂停联网或解除配对。解除后，历史信件留在本机的旧信箱，不会撤回已发内容。",
    "若一方离线，另一方可能收不到解除通知，建议双方分别确认。卸载程序不会清除本机信箱。",
    x=34,
    color=GREEN,
    width=532,
)
doc.showPage()
start(
    4,
    "原地升级，保留你的窗边",
    "从 1.2 起，安装版会自动检查正式发布的版本。更新不需要重新配对，也不用重装素材。",
)
shot("update-settings", 34, 144)
point(
    164,
    "01   检查新版",
    "默认每天从 GitHub 检查。也可在“偏好”或",
    "任务栏右下角彼端图标的菜单里点“检查更新”。",
    "没有发布或网络异常时，当前版本仍可使用。",
)
point(
    264,
    "02   后台下载",
    "自动更新开启后，发现新版就会下载完整安装包。",
    "下载过程中可以取消。关闭自动更新后，仍然能",
    "手动检查和下载。暂停联网期间不会自动检查。",
)
point(
    366,
    "03   选择安装时机",
    "点“立即更新”会退出、原地安装并重新启动。",
    "不点它，开启自动更新时会在退出彼端时安装。",
)
rule(444)
point(
    477,
    "关闭窗口不等于退出",
    "点右上角的关闭键只会收起小窝。要退出，请点偏好页最下方的“退出彼端”或用托盘菜单。",
    "关机前已经下载好、尚未安装的更新，下次启动时会重新校验。校验不通过不会执行该文件。",
    x=34,
    color=GREEN,
    width=532,
)
point(
    582,
    "从早期版切换",
    "0.5 及更老版本使用独立的安装标识。首次切换前，请从 Windows 已安装应用中卸载旧版彼端。",
    "1.0、1.1 窗边版请先退出程序，直接运行新安装包。后续会复用安装路径，避免多装一份。",
    "旧版的本机数据会保留，但不会自动转换为窗边版的新信箱。",
    x=34,
    color=GREEN,
    width=532,
)
point(
    697,
    "下载或更新失败怎么办？",
    "检查网络和可用磁盘空间，再点“检查更新”。手动安装时仅使用可信发行来源的安装包。",
    "自动更新会访问 GitHub，发送版本号等请求信息，不上传素材、信箱、配对信息或本机存档。",
    x=34,
    color=GREEN,
    width=532,
)
doc.showPage()
doc.save()
print("Created 4 pages:", HERE / "guide.pdf")
