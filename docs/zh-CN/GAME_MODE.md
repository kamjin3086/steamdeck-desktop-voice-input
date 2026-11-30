# Decky 游戏模式语音输入

[English](../GAME_MODE.md) | 简体中文

这是待 Steam Deck 真机验收的测试构建。桌面和游戏模式共用一套 X-ASR 模型文件和识别实现，各自拥有录音进程和模型实例；不依赖跨会话后台服务。模型是 Android 版同款 X-ASR 480 ms INT8 中英标点版，使用四路径解码。

## 安装游戏模式插件

桌面版**默认不装** Decky 插件。先自行安装 [Decky Loader](https://decky.xyz/)，再在应用里手动确认：

1. 桌面模式打开 **Steam Deck Voice Input**，展开 **Settings**。
2. 点 **Install Decky plugin…** 并确认。应用会先检查 Decky 的 `~/homebrew/plugins` 是否存在，不会替你安装 Decky。
3. 确认后复用已校验的 X-ASR（缺了才下载），复制插件文件，并在 Decky 正在运行时重启它。如果 Decky 是系统服务或目录归 root，会打开 Konsole 让你输入 Deck 密码；取消授权不会写入任何文件。Decky 当时没运行的话，需要重启 Deck。
4. 回到游戏模式，打开 `…` → Decky，列表里应出现 **Deck Voice Input**。只装了桌面版时，应用会明确提示找不到 Decky，而不是装作已安装。

仍可用终端执行 `bash init.sh --with-decky ./deck-voice-input.zip`；从源码构建 ZIP 用 `./scripts/build-decky.sh`，测试包内也自带 ZIP。自定义插件目录用 `--decky-plugins-dir`。只有向 Decky 管理的目录复制文件、或重启系统级 Decky 服务时才用 sudo；插件本身以登录用户身份运行，没有额外权限。

安装游戏模式插件会给桌面选择 X-ASR，但保留已有背键绑定。单独运行 `./init.sh` 会保留已有的本地模型选择；可用 `./init.sh --model xasr` 或桌面 GUI 切换。搬动目录后要重跑双模式安装命令，更新桌面快捷方式和 Decky 的路径。

## 使用

- **桌面模式：**从快捷方式启动 **Steam Deck Voice Input** 后，按住 **L5**（或原来绑定的键）说话。保留原来的分段输入，松手结束。想在应用内试说或整理文字，先点 **Draft** 文本框，说完可编辑，再点 **Copy** 复制整个草稿（编辑时也可按 Ctrl+Shift+C）；**Clear** 清空草稿，按 Ctrl+Z 可撤销。模型、背键和启停选项位于 **Settings**；日志位于 **Activity log**。
- **游戏模式：**先让支持 Steam 屏幕键盘的输入框获得焦点，再打开 `…` → Decky → **Deck Voice Input**。点 **Start recording** 录音，停顿或点 **Stop recording** 结束。识别结果会填入可编辑的 **Draft** 文本框。点 **Copy** 只复制，不关闭面板、不发送；**Clear** 只清空草稿；点 **Send to text field** 会关闭侧栏并通过 Steam 屏幕键盘发送编辑后的草稿；**Discard** 放弃，不会输入。本版游戏模式不占用背键。
- 每轮最多 30 秒。游戏插件仅用离线模型，不读取桌面云识别设置，也不将录音和识别文本写盘。离开录音面板会丢弃本轮，卸载插件时会结束录音进程。

游戏模式不保证所有游戏或 Proton 应用都接受文字。目标必须在侧栏关闭后恢复焦点，并能接收 Steam 键盘发出的字符；Steam 接口不报告目标是否接收成功。本版不使用 KDE 剪贴板或盲发按键作后备。

热词（可选）：在 `~/.config/voice-input/config.json` 的现有 `asr` 对象中增加 `"hotwords": "Android Studio\nSteam Deck"`，使用换行分隔词条。支持普通汉字、英文字母、数字和空格。修改后重启桌面应用；游戏模式下次录音前会读取。

## 真机验收

1. 记录 SteamOS、Steam、Decky 版本。测试桌面快捷方式、L5、重绑和在 Kate 中输入中英混说。
2. 游戏模式分别测试 Steam 文本框、支持虚拟键盘的游戏聊天和一个 Proton 游戏。检查中英文、返回焦点和是否只插入一次。
3. 测试空录音、无麦克风、录音时离开插件、连续点发送，以及桌面→游戏→桌面切换。确认录音结束或卸载后释放麦克风。请使用非敏感输入框。
4. 准备好模型和依赖后断网验证两个入口。开发机的录音回放和 ZIP 构建不等同于这一轮 Deck 验收。
