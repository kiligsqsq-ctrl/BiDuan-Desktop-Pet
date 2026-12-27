# 彼端桌宠

**彼端 · 窗边 1.2.1** 是给异地情侣的 Windows 10 / 11 x64 桌宠。一个人也可以离线使用。配对后，你可以让桌宠演出另一半主动分享的近况，或者给对方寄一张会动的小纸条。

[下载 Windows 安装程序](https://github.com/kiligsqsq-ctrl/BiDuan-Desktop-Pet/releases/latest) · [图文指南](windowseat/guide.pdf) · [开发与构建](windowseat/README.md) · [更新发布流程](windowseat/更新发布.md)

## 安装和升级

在 Releases 的 **Assets** 中选择 `BiDuan_Window_Setup_版本号_x64.exe`。安装包自带运行环境和 520 个原片，不需要 Python。GitHub 自动提供的 Source code 压缩包是开发用的源码，不是安装程序。

- 0.5 及更早版本：从托盘退出，在 Windows 应用列表卸载旧程序后安装。保留旧档案，不会自动转换为窗边版信箱。
- 窗边 1.0 / 1.1：从托盘退出后直接运行新包，沿用原目录、配对和信箱。
- 窗边 1.2 起：在“偏好”中检查更新。默认每天自动检查，有新版时下载并在退出彼端时安装。关闭窗口只收至托盘。

Windows 安装包尚未进行代码签名。请核对仓库来源、文件名和 SHA-256。自动更新只接受本仓库不可变的正式发行版，不跟随源码提交。

## 两个人怎么用

1. 双方都装好彼端，进入“两个人”。一方生成邀请，另一方私下收到后加入。双方核对 8 位数字并各自确认。
2. 打开近况分享，再选择工作、吃饭或睡觉等状态。另一方选择查看对方的近况。不会监测窗口、位置或键盘输入来推断状态。
3. 从动作册选一个动作，写下想说的话。对方可以重播或回抱。回执表示设备收到，不是已读。

默认中继是 ntfy.sh，不需要两人租服务器。双方都需要能访问该服务；中继可看到 IP、时间和随机频道等元数据。另有[自建双人中继源码](windowseat/service/README.md)，不代表官方服务已经部署。

源码入口为 `windowseat/main.py`。开发者可从安装版运行 `python windowseat/restore_pack.py` 恢复已校验的 520 个 GIF。仓库可公开阅读，不等于允许单独提取、商用或再分发角色素材。第三方许可见 [Lucide](assets/branding/lucide-LICENSE.txt) 和 [dsh-pet](docs/dsh-pet-LICENSE.txt)。

<details>
<summary>早期 0.5.0 MVP 历史说明（以下功能、目录和打包流程仅适用于旧版）</summary>

<img src="assets/branding/biduan_icon.png" alt="彼端桌宠图标" width="120">

彼端桌宠是一款为异地情侣设计的 Windows 桌面陪伴应用。它把两个人的状态、轻互动和留言放到桌面上，让陪伴不必总以打开聊天软件开始。

当前版本为 **0.5.0 MVP**。小福猩和小粉猩可以演出你的近况，也可以演出 TA 发来的动作。双击桌宠打开小窝，在“点播”里试试“牵手散步”，再用“发给 TA”邀请对方一起看。两台电脑需要先在“互动”里选择同一个私人共享目录。

新版参考 [dsh-pet](https://github.com/PC2005-cloud/dsh-pet) 的动作分组、点播和拖拽设计，用 Python 和 Pillow 绘制了 120 个程序动画，其中 12 个为双人场景。原版 GIF 仍可选。参考项目的 [MIT 许可](docs/dsh-pet-LICENSE.txt) 随附。

> 当前版本已经可以安装和试用，但仍属于早期 MVP。它没有官方云服务器、账号系统、实时绑定和商业代码签名，不应被理解为正式商用版本。

## 产品想解决什么

- **低打扰地陪伴**：桌宠常驻桌面，不需要频繁打开聊天窗口。
- **一眼理解状态**：工作、吃饭、睡觉、开心等状态直接表现为角色动作。
- **保留两个人的小事**：留言、互动、纪念日和陪伴值都保存在本机。
- **给联网版验证方向**：先用共享文件夹完成双机试用，再决定账号、云同步和情侣空间如何落地。

## 当前已经实现

- 透明、置顶、可拖动的 Windows 桌宠，支持右键菜单和系统托盘。
- 单击回应、快速拖动松手反弹、可选漫游、动作搜索、动态预览和远程点播。
- 11 类状态、共 61 个状态 GIF（其中 3 个可用于开机招呼），另有 1 个拖拽专用动作。
- 同类动作可按 10 秒、30 秒、60 秒或 5 分钟轮换，默认 60 秒。
- 可选择桌面表现“我的状态”或“TA 的状态”，该选择仅影响本机。
- 轻轻碰你、抱抱、喂糖、休息等温柔互动。
- 心情、能量、想念三个陪伴值。
- 在一起天数、纪念日倒计时和留言信箱。
- 共享文件夹自动同步，以及手动导出/导入同步文件。
- 软件图标、托盘图标、开机启动、中文安装和卸载程序。
- 本地 JSON 持久化，升级和卸载不会主动删除情侣资料。

完整功能与现有限制见 [当前功能说明](docs/FEATURES.md)。后续版本规划见 [产品路线图](docs/ROADMAP.md)。

## 快速使用

### 安装版

发布安装包不会提交到源码仓库。开发者可在本地执行：

```powershell
.\build_release.ps1 -Legacy
```

构建完成后，安装包位于 `release\BiDuan_Setup_0.5.0.exe`。

### 从源码运行

环境要求：Windows 10/11、Python 3.12、Git LFS。

```powershell
git lfs install
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\src\biduan_pet.py
```

第一次运行时，双击桌宠打开“情侣小窝”，填写昵称和纪念日。在“动作”页选择桌面显示自己还是 TA 的状态；需要双机同步时，在“互动”页让双方选择同一个云盘共享文件夹。

## 数据与隐私

当前版本不要求注册账号，也不会把数据上传到彼端自己的服务器。用户数据默认保存在：

```text
%APPDATA%\BiDuanPet
```

启用自动同步后，程序只在用户选择的共享目录中读写彼端同步 JSON。共享目录的上传和传输由 OneDrive、坚果云等第三方云盘完成。

默认启动时和每小时向 GitHub 查询本仓库最新公开发行版，可在设置中关闭。请求不带昵称、留言或互动内容。发现新版会提示，下载安装由使用者决定。

## 项目结构

```text
assets/                 品牌图标和 GIF 动作资源
docs/                   功能、路线图、开发和产品文档
installer/              Inno Setup 安装脚本和版本信息
src/biduan_pet.py       桌宠主程序
tests/test_core.py      状态、同步和动画资源测试
tools/                  图标与动画资源导入工具
build_exe.ps1           构建独立 EXE
build_release.ps1       构建 EXE 和 Windows 安装包
```

## 开发与构建

- [当前功能说明](docs/FEATURES.md)
- [后续产品路线图](docs/ROADMAP.md)
- [源码开发指南](docs/DEVELOPMENT.md)
- [完整产品计划](docs/product_plan.md)

运行测试：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s .\tests -v
```

当前测试覆盖状态迁移、双机同步、动作清单、GIF 帧加载、透明边缘处理和桌面状态来源等核心逻辑。

## 素材与授权

本仓库目前未声明开源许可证。公开可见仅用于展示和协作，不代表源码或 GIF 素材自动获得复制、商用或再分发授权。GIF 动作资源由项目所有者提供，其他用途需单独确认权利，详见 [动画素材说明](assets/animations/README.md)。

</details>
