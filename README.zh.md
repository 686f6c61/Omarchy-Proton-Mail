# Omarchy Proton Mail

[English](README.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Italiano](README.it.md) | **中文**

一个 [Omarchy](https://omarchy.org) shell 插件：在状态栏显示 **Proton Mail
未读邮件数**，新邮件到达时发送**桌面通知**；如果你开启，还可以在面板中列出
**最近的邮件**。

无需浏览器扩展，无需 Proton Mail Bridge。免费和付费 Proton 账户均可使用。
已在 Omarchy 4.6 上测试。

![显示最近邮件的面板](preview.png)

![新邮件通知](docs/notification.png)

## 安装

```bash
omarchy plugin add https://github.com/686f6c61/Omarchy-Proton-Mail --enable
```

仅此一步：插件完全位于自己的文件夹中
（`~/.config/omarchy/plugins/io.github.686f6c61.proton-mail/`），不会向其他
位置复制任何文件，也不会改动其他配置。不需要管理员权限。

点击小组件并选择**打开 Proton Mail**。它会以 Web 应用窗口的形式打开，并使用
独立的浏览器配置文件，因此只需登录一次，且与你的主浏览器互不影响。

### 依赖

除浏览器外，其余均随 Omarchy 提供：

- 一个基于 Chromium 的浏览器（Brave、Chrome、Chromium、Edge、Vivaldi、Opera
  或 Helium），用于打开 Web 应用。如果你的默认浏览器是其中之一，则使用它。
- `python3`（仅标准库）、`jq` 和 `hyprctl`。

### 可选：应用启动器条目

通过小组件即可打开 Proton Mail。如果还想让它出现在应用启动器
（SUPER + 空格）中，请自行创建条目：

```bash
P=~/.config/omarchy/plugins/io.github.686f6c61.proton-mail
omarchy webapp install "Proton Mail" https://mail.proton.me \
  "$P/assets/proton-mail.png" "$P/bin/omarchy-protonmail-focus-or-launch"
```

如果你使用邮件列表（见下文），请在最后一个带引号的参数内追加
` --messages`。

## 使用

- **左键或右键单击**：打开面板。面板显示当前状态、一行用于打开或聚焦
  Proton Mail 的条目，以及两个开关。
- **中键单击**：直接打开或聚焦 Proton Mail。已有窗口会被聚焦，不会重复打开。
- **键盘**（面板打开时）：上/下移动，回车激活，Esc 关闭。
- 点击通知同样会聚焦 Proton Mail。

![小组件状态：未打开、已打开、有未读、超过 99](docs/states.png)

| 小组件               | 含义                             |
|----------------------|----------------------------------|
| 󰇯 变暗               | Proton Mail 未打开               |
| 󰇯 正常               | 已打开，没有未读                 |
| 󰇮 N（高亮）          | N 封未读邮件                     |
| 󰇮 99+（高亮）        | 未读超过 99 封                   |

在垂直状态栏上，小组件只显示图标；数量由高亮和提示文字体现。

小组件实时跟随 Omarchy 的语言设置（Setup > Region > Language）。内置
English、Español、Français、Deutsch、Italiano 和 简体中文；其他语言回退到
英语。翻译是 `i18n/` 中的普通 JSON 文件，欢迎贡献新的翻译。

## 工作原理

**未读计数。** Proton Mail 会把它写在页面标题中——
`(3) Inbox | you@example.org | Proton Mail`——而合成器本来就会把窗口标题报告
给 shell。小组件直接从那里读取：停留在状态栏时没有轮询、没有定时器，也没有
辅助进程。任何窗口都算数：Web 应用、显示 Proton Mail 的普通浏览器标签页，
或者 Proton 的桌面应用（如果其标题带有计数）。

**通知。** 计数增加时发送一条通知。打开 Proton Mail 时已有的未读邮件不会
触发通知。

**最近的邮件（可选，默认关闭）。** 在面板中打开*显示最近的邮件*，然后关闭
Proton Mail 并从小组件重新打开。在此模式下，Web 应用由
`bin/omarchy-protonmail-broker` 以 `--remote-debugging-pipe` 启动：浏览器
通过从 broker 继承的两条管道传输 DevTools 协议，因此**不存在任何调试端口**
（无论固定还是随机）可供其他程序连接。broker：

- 在你的运行时目录中的 unix 套接字上只响应一种只读请求
  （`$XDG_RUNTIME_DIR/omarchy-protonmail/broker.sock`，位于 0700 目录内，
  权限 0600，并通过 `SO_PEERCRED` 检查对端）：最近几行的发件人、主题、时间
  和未读标记，均经过截断。不提供邮件正文和 Cookie，也无法在页面中执行任何
  代码；
- 该请求由 `bin/omarchy-protonmail-recent` 发出，小组件仅在面板打开或计数
  变化时运行它；
- 把你在邮件中点击的链接转交给默认浏览器，使其在你的主配置文件中打开。
  只有当浏览器自身报告该链接是由一次点击打开时才会这样做，每个标签页只转交
  一次，十秒内最多五次。由其他来源（脚本、扩展）打开的标签页保持原样，发生
  跳转的窗口永远不会被触碰，因此通过身份提供商登录可以正常进行。

以你的用户身份运行的所有进程都处于这一边界之内——Linux 桌面就是这样工作的
——所以这项功能需要你主动开启，而不是默认启用。开关关闭时，上述内容都不会
运行：Proton Mail 只是一个普通的 Web 应用窗口，插件只读取它的标题。

邮件内容由发件人撰写。它在三个层面（broker、客户端、小组件）被限制长度，
并且始终只以纯文本绘制。

## 设置

面板中的两个开关在点击时即被保存。所有设置也可以在终端中实时修改：

```bash
omarchy bar set io.github.686f6c61.proton-mail notify false
omarchy bar set io.github.686f6c61.proton-mail showMessages true
omarchy bar set io.github.686f6c61.proton-mail recentCount 7
omarchy bar set io.github.686f6c61.proton-mail nickname "我的邮箱"
```

- `notify`（默认 `true`）：计数增加时发送桌面通知。
- `showMessages`（默认 `false`）：列出最近的邮件，如上所述。
- `recentCount`（1–20，默认 5）：列出的邮件数量。
- `nickname`（默认空）：没有未读邮件时面板标题显示的文字，用于替代
  “收件箱已处理完毕”。

## 故障排除

- **面板提示关闭 Proton Mail 并从此处打开**：当前窗口不是以邮件列表模式
  启动的。关闭它并使用小组件打开。
- **面板提示登录**：请在 Proton Mail 窗口中登录；它的配置文件有独立的会话。
- **计数一直为零**：计数读取自窗口标题开头的 `(N)`。可用
  `hyprctl clients -j | jq '.[].title'` 检查标题。
- **已登录但列表为空**：Proton 修改了页面。请提交 issue；选择器位于
  `bin/omarchy-protonmail-broker`。
- **执行 `omarchy plugin update` 后面板没有变化**：shell 可能仍加载着插件的
  旧版本。请运行 `omarchy restart shell`。
- **什么都没有打开**：未找到基于 Chromium 的浏览器。可用
  `omarchy install browser chromium` 安装一个。

## 从 1.x 升级

版本 2 使用新的插件 ID，并且不再使用 `install.sh`。请先移除旧版本；你的
Proton Mail 会话会被保留。

```bash
omarchy plugin remove 686f6c61.proton-mail --yes
rm -f ~/.local/share/omarchy-protonmail/omarchy-protonmail-* ~/.local/share/omarchy-protonmail/proton-mail.*
omarchy webapp remove "Proton Mail"
```

然后按上文安装。`language` 和 `intervalSec` 设置已移除：小组件跟随 Omarchy
的语言，并且不再轮询。

## 移除

```bash
omarchy plugin remove io.github.686f6c61.proton-mail --yes
```

如需同时删除 Proton Mail 的浏览器配置文件（你的会话）和可选的启动器条目：

```bash
rm -rf ~/.local/share/omarchy-protonmail
omarchy webapp remove "Proton Mail"
```

## 开发

```bash
node --test tests/*.test.mjs
python3 -m unittest discover -s tests
omarchy plugin validate .
omarchy agent look plugin . --set unread=3 --set mailOpen=true
```

## 许可证

[MIT](LICENSE) © 686f6c61 <github@00b.tech>。Proton Mail 是 Proton AG 的商标；
本项目与 Proton 无关联，也未获得其认可。
