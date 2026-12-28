# 彼端 · 窗边

彼端桌宠的 Windows 10 / 11 x64 客户端。**目前仅内置小福猩和小粉猩系列**，更多 IP 系列见[产品路线图](../docs/ROADMAP.md)。本地导入 GIF 只用于自定义动作。

一个人可以离线养桌宠，配对后只联系经自己确认的另一半，没有陌生人匹配或公共聊天室。可在桌面看对方主动分享的近况，传递一段动作和一句话。没有自动读取窗口、摄像头、位置或输入内容来猜测你的近况。

先看 [图文说明](guide.pdf)。在 [GitHub Releases](https://github.com/kiligsqsq-ctrl/BiDuan-Desktop-Pet/releases/latest) 选择 `BiDuan_Window_Setup_版本号_x64.exe`，可离线安装，不要求用户安装 Python。
从 0.5 切换时，必须先从 Windows 的应用列表中卸载早期版；旧版数据保留，不自动导入窗边。窗边 1.0 和 1.1 用户从托盘“退出彼端”后直接运行新包，沿用安装目录、档案、信箱和已选中继。
从 1.2 开始，安装版默认自动检查和下载正式更新，退出程序时原地安装，也可在“偏好”中立即更新。关闭窗口只收至托盘。更新来源、发布条件和测试方法见 [更新发布流程](更新发布.md)。

## 交付功能

- 在偏好或托盘中手动检查更新，下载可取消。关闭自动更新后可以手动检查、下载和安装；暂停联网时停止检查和下载。未安装的源码或隔离测试实例不进行网络更新。
- 透明桌宠，默认 104 px，滚轮或偏好可设 64 至 168 px。可置顶、隐藏、找回、安静陪伴或自选开机启动。关闭主窗保留托盘。
- 单击头部和身体、悬停、双击、拖动、右键菜单。默认拖动原片为小福猩《拎起来》和小粉猩《全速前进》。拖动由鼠标控制，不发消息。
- 520 个不同的透明原始 GIF，9,995 帧：258 段小福猩、16 段小粉猩单人、246 段双人。按标题、文件名、主题、近况或角色查找，收藏、最近使用、分页、跳页、试播、指定待机或拖动。素材和文件对应关系见 sources.json。
- 11 类近况持续循环，默认到手动结束，也可设为 1 小时。同类候选每 10、30、60、300 秒轮换，默认 60 秒，轮完前不重复。单一候选持续循环。互动结束后恢复近况；开启安静陪伴或隐藏桌宠会暂停自动播放。
- 没有重画或换色。小粉猩缺少洗澡与如厕的直接原片，分别用现有双人《帮你吹头发》《开门啦》表达，可以自己改。两角色均可在动作册分别指定各近况、拖动与待机动画。
- “导入 GIF”在本机保存副本，单批上限 100，按内容去重；“文件夹”只建文件索引，最多显示 50,000 条，不复制原文件。断开文件夹不改动源素材。可用 GIF 为 2 至 140 帧，长边不超过 1280 像素，单文件不超过 12 MiB，总帧像素不超过 6500 万。只在本机使用，不发送文件或本机路径。
- 第一次配对：一方生成邀请，另一方粘贴加入，15 分钟内双方核对 8 位数字后各自确认。默认只做本机陪伴。配对后自行打开分享，之后手动选择的近况才会同步，分享最多 1 小时。角色选择与跟随来源独立。
- 动作和文字、回抱、收信动画、隐藏来信正文、草稿、未读、设备回执、断网重试和解除配对后的只读旧信箱。回执不是已读。公开中继有可用性和限流约束；未收到设备回执的信最多自动重试 7 天，未承诺送达时限。
- 双方需可访问同一个中继。默认 ntfy.sh 不要求普通情侣租服务器或注册，但公共频道不在服务端限制订阅人数。客户端锁定对方并校验加密消息，仍应私下传递邀请码并核对数字。运营者可以部署[专用双人中继](service/README.md)，让每对情侣在服务端也只有两个设备位置。有服务端代码，不代表公网已经部署。
- 交互和信件只发送内置动作编号。1.0 的 220 个动作编号保持不变；1.0 收到 1.1 新动作时会显示“来信”并保留附言。建议双方更新。收件后是否自动播放可单独设置，默认关闭。

## 选片与验证

完整目录包含 17,267 个 GIF（约 15.14 GiB）。清点尺寸、帧数、透明信息与内容摘要，对候选抽取多个姿态对比、检查边缘与居中情况，再按场景核对缩略图，避免文字贴纸、整块背景或相似动作挤占名额。保留原有 220 个，再增加 300 个。520 个入选文件来自原创动态目录及小粉猩目录。安装包不携带整库、个人目录路径或开发预览。可用 prepare_assets.py 和 verify_pack.py 对来源字节和打包文件进行复核。

## 运行和数据边界

- main.py 为入口；desktop.py、motion.py 管桌面和原片播放；album.py、preferences.py、pairing.py、letters.py 分管界面；bond.py、courier.py、vault.py 分管协议、传输和本机持久化。
- 正常运行的存档位于 Windows 本用户本地应用数据目录下的 BiDuanWindow/window.db，导入的本地 GIF 在 own/。程序卸载保留这些数据。不要公开、跨用户复制或提交存档。导入图片副本不是加密图片。
- 正文、草稿及连接密钥等使用 PyNaCl 加密后保存，存档主密钥由 Windows 当前用户的 DPAPI 保护。SQLite 索引和投递元数据不全部加密。不能防范已能使用同一 Windows 用户身份的其他软件。
- 通过 HTTPS 发送加密数据包，动作使用内置素材编号。中继可见 IP、时间、随机频道、数据长度，可能暂存密文。不要公开邀请码或核对信息。连接不代表对方正在线。离线解除配对不保证送达另一端。
- 只读参考：[ntfy 订阅接口](https://docs.ntfy.sh/subscribe/api/)、[服务限制](https://docs.ntfy.sh/publish/#limitations)、[隐私说明](https://docs.ntfy.sh/privacy/)。
- 角色只使用用户提供的 GIF，不包含旧版重绘角色。主画面背景和彼端品牌图标独立于角色素材。仓库公开不等于对角色素材另行授权。

## 本地开发

从项目根目录、PowerShell 7 运行。已验证的环境为 Python 3.12 x64、PyInstaller 6.21、Inno Setup 7（含简体中文，ISCC.exe 在 PATH 或 .tools 下）、Node 24（专用中继测试）。依赖见 windowseat/requirements.txt。图标定义和许可证还依赖根目录下 assets/branding/ 中的 icons.json 与 lucide-LICENSE.txt。

品牌图标源文件是 [biduan-window.png](../assets/branding/biduan-window.png)。从项目根目录运行 `.\tools\build_window_icon.ps1` 可生成 16 至 256 像素的 10 档 [Windows 图标](../assets/branding/biduan-window.ico) 和[文档用预览图](../assets/branding/biduan-window-256.png)。程序、托盘、顶栏和安装程序共用这份 ICO；更换角色无需重新制作图标。

源码只记录窗边版的动作清单和摘要，不在 Git 中重复托管 520 个 GIF。先安装使用同一份动作清单的正式安装包，以下命令自动从注册表定位它；也可以给 restore_pack.py 传入程序安装目录。脚本只在项目 pack 内补齐清单所列文件，不读取个人目录和信箱。完整测试需要 Node 24，静态检查另需 Ruff。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r windowseat\requirements.txt ruff
.\.venv\Scripts\python.exe -X utf8 windowseat\restore_pack.py
.\.venv\Scripts\python.exe -X utf8 windowseat\main.py --isolated-session
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s windowseat -p 'test*.py' -v
.\.venv\Scripts\python.exe -X utf8 windowseat\verify_pack.py windowseat\pack
.\.venv\Scripts\ruff.exe check windowseat
.\windowseat\verify_windows.ps1 -Program "$PWD\.venv\Scripts\python.exe" -Loopback
node --test windowseat\service\test.mjs
.\.venv\Scripts\python.exe -X utf8 windowseat\verify_intervals.py
.\windowseat\build.ps1
```

- 常规测试和 Loopback 只使用本机回环服务及虚构档案。隔离运行会创建临时档案，不会访问正式信箱。verify_windows.ps1 可用 -Program 指定打包的应用做单机界面验收。另可运行 verify_release.py 加打包的 BiDuanWindow.exe 完整路径，对两个隔离实例执行专用服务回环验收。公网测试必须另行明确获准；打包流程不会自动向公网发送任何测试。
- 首次准备本机素材可用 prepare_assets.py 加源目录路径。已有 pack 时直接验证即可。不要重新绘制、修改或替换原文件，也不要改变已发布的动作编号。添加素材需同步维护清单、数量和验证用例。art/ 下曾废弃的图不属于应用资源。
- guide.pdf 是随包交付的本地说明。需要刷新时先跑界面测试，再用装有 ReportLab 的 Python 运行 make_guide.py。该脚本依赖系统微软雅黑和 artifacts/station 下隔离测试的截图。
- 独立动作图鉴共 14 页，按角色与场景排列，可按标题和原文件名索引。用同时安装 PySide6 和 ReportLab 的 Python 运行 make_catalog.py 生成，不会改变 GIF。仅重新选片时需要设置 `BIDUAN_ASSET_ROOT` 指向原始库；普通构建无需原始库。
- build.ps1 会校验完整素材、TLS、_cffi_backend、PDF 和图标，在不联网的临时档案中启动实际 EXE。通过后才运行 ISCC。构建时会逐档比对主程序和安装器内嵌的 Windows 图标与品牌 ICO，也可用 `verify_pack.py --icon 程序路径` 单独复查。每次构建目录均带时间戳；同版本输出会更新 release 下同名安装程序与说明。不可单独移动 onedir 目录内的 EXE。
- 自动检查只跑无须原片的核心和服务测试以及旧版兼容测试。发布前仍须从安装版恢复原片，运行完整测试、安装包检查和桌面交互验收。

## 仍待完成

- 当前安装包未做 Windows 代码签名；自动更新依赖指定 GitHub 仓库、不可变发布及 SHA-256 校验，不相当于开发者独立签名。App 内只显示设备回执，不提供“在线监视”或已读追踪。
- 面向大众发布前应先确认素材再分发许可，配置专用服务、故障监控和隐私说明，再进行多地区双机和目标并发测试。授权、上线或费用相关操作需单独决定。
- 后续可考虑多设备换机、用户自主清理本机数据、可选择的离线导出和同步的自定义动作包。当前不自动上传用户素材或备份本机信箱。
