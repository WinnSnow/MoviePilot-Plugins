# 企微可信IP守护 2.0.2 · MoviePilot V3

维护同一家企业下多个自建应用的可信 IPv4。保留其他服务器和管理员添加的地址，只替换本插件添加并回读确认的动态 IP。支持 CookieCloud 恢复、扫码登录、短信验证、PushPlus 提醒和企微应用指令。

## 快速使用

1. 在 V3 插件市场添加 `https://github.com/WinnSnow/MoviePilot-Plugins`，选择作者 **WinnSnow** 的 **企微可信IP守护**。从本仓库 V2 升级前，备份配置和整个 `/config/plugins/WeComIPGuard/` 目录，停用旧实例。
2. 在 MP 开启企业微信自建应用的交互，允许对应用户执行指令。在插件「通知设置」选择同名连接，填写管理员个人 UserID。默认只有主实例接收企微指令。
3. 首次先留空管理应用列表，进入「高级设置 → 仅检测 IP」核对出口。在插件配置里启用并保存，向企微应用发送 `/状态` 或 `/wxstatus` 查看状态。
4. 需要登录时发送 `/登录` 或 `/wxlogin`，扫码并确认。企业微信要求短信验证时，由登录发起人在原应用发送 `/验证码 012345` 或 `/wxcode 012345`，用收到的六位数字替换示例，保留开头的零。两种写法也支持在数字前加 `+`。单发 `/验证码` 或 `/wxcode` 可查进度。也可在「登录管理」输入验证码。
5. 核对企业身份和出口 IP 后，在「应用管理」选择应用并保存。插件会立即检查并按需同步可信 IP，可展开应用查看写入前快照和回读结果。

发送 `/帮助` 或 `/wxhelp` 查看全部 10 组[中英文指令](https://github.com/WinnSnow/MoviePilot-Plugins#指令列表)。两种写法可以混用。菜单、回复标题和日志保留英文指令。

V3 保持独立的云端核验。CookieCloud 服务器的企微 Cookie 失效时，若本地扫码登录仍有效，不影响功能使用。若本地也已失效，请在「登录管理」扫码，或更新 CookieCloud 中的企微 Cookie 后点「立即同步」。测试连接只确认下载与解密，结果单独显示。

V3 使用宿主管理的浏览器。若企微应用因可信 IP 失效暂时发不出二维码，可在插件「登录管理」扫码，或使用已配置的个人 PushPlus 提醒。

[完整说明](https://github.com/WinnSnow/MoviePilot-Plugins#readme) · [V3 升级和验收](https://github.com/WinnSnow/MoviePilot-Plugins/blob/main/docs/V3.md)
