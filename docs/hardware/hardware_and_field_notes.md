# Yaesu FTDX9000 与 FTDX101MP/D：RS-232C 物理层与实机行为差异 / 已知坑

调研日期：2026-11-20。范围：RS-232C/USB 物理层、菜单、协议怪癖、社区实测。
方法说明见文末「检索条件与局限」，**凡未取得一手材料的条目一律标注"未证实"，不做推测填充。**

## 0. 证据等级标记

| 标记 | 含义 |
|---|---|
| `[官方文档]` | Yaesu/Vertex 官方手册原文（本次均已实际抓取到全文或页面图像） |
| `[实机代码]` | 开源实现（Hamlib / flrig）中针对真机调通后固化下来的参数与代码注释 |
| `[实机日志/issue]` | 开发者或用户在 issue 里贴出的真机行为、日志、Yaesu 官方回信 |
| `[论坛口述]` | 仅论坛/帖子里说，无一手材料；本文按"未证实"处理 |
| `[推断]` | 由官方引脚/图解推出的技术结论，非原文明说 |

---

## 1. FTDX9000（FTdx9000D / Contest / MP）RS-232C 物理层

### 1.1 电平：真 RS-232，内置电平转换，**不需要**外加接口盒

> "The **FTdx9000** series has a **built-in level converter**, allowing direct connection from the rear-panel **CAT** jack to the serial port of your computer **without the need of any external boxes**."

[来源: https://ia801508.us.archive.org/5/items/FTDX9000_PEP9000_CAT_MANUAL_EH010H121/FTDX9000_PEP9000_CAT_MANUAL_EH010H121_djvu.txt] `[官方文档]`

- 结论：**不是 TTL**，与 FT-817/857 那种"ACC 口 TTL + 外置转换盒（CT-62 类）"的场景不同类；FTDX9000 是机内已做 RS-232 电平转换的 DCE 式串口，可直连 PC 的 COM 口。
- 关于 CT-62 本身的电平规格：本次未取得 Yaesu 对 CT-62 的一手原文（检索受限，见文末），故**"CT-62 内部是 TTL/电平转换"这一说法本文不背书 —— 未证实**。可确证的只是"FTDX9000 侧不需要外部转换盒"。

### 1.2 线序：直通线，**不要** null-modem（不需要 2-3、7-8 交换）

> "Purchase a **standard serial cable (not the so-called "null modem" type)**, ensuring it has the correct gender and number of pins…"

[来源: https://ia801508.us.archive.org/5/items/FTDX9000_PEP9000_CAT_MANUAL_EH010H121/FTDX9000_PEP9000_CAT_MANUAL_EH010H121_djvu.txt] `[官方文档]`

官方引脚表（CAT JACK，手册第 1 页图）：

| Pin | 名称 | I/O | 说明 |
|---|---|---|---|
| 1 | N/A | — | — |
| 2 | **SERIAL OUT** | Output | 电台→电脑的数据 |
| 3 | **SERIAL IN** | Input | 电脑→电台的数据 |
| 4 | N/A | — | — |
| 5 | GND | — | 信号地 |
| 6 | N/A | — | — |
| 7 | **RTS** | Input | "When the computer is not ready to receive data, this port goes to **L** for inhibit the transmit data **from the transceiver**" |
| 8 | **CTS** | Output | "When the transceiver is not ready to receive data, this port goes to **L** for inhibit the transmit data **from the computer**" |
| 9 | N/A | — | — |

[来源: https://archive.org/download/FTDX9000_PEP9000_CAT_MANUAL_EH010H121/page/n1_w1400.jpg] `[官方文档]`

- `[推断]` 关键点：电台的 **pin2 是"发"、pin3 是"收"**，与 PC（DTE）的 pin2=TXD/pin3=RXD **正好相反方向**，所以一根 1:1 直通线就已经完成收发交叉；再用 null-modem 反而会把 TX/RX 接反 → 完全不通。这就是官方强调"不要 null-modem"的物理原因。
- 连接器公母：官方手册**只用图**、从不写"male/female"。手册第 1 页的 DB-9 编号图把 **①号脚画在右下**（②~⑤ 自右向左），这是**母头（socket）**的正视图编号惯例；而 FTDX101 手册的同一张图把 **①号脚画在左上**（见 §2.2），两张图互为镜像。`[推断]` 因此 FTDX9000 侧为母座、FTDX101 侧图形为公头画法。**两机性别以实物为准，本文标注为"图面推断，未证实"。**
- 光耦隔离：两机官方手册均**未提及**任何隔离措施，本次也未找到任何实测资料讨论隔离 → **未证实（不要假定 CAT 口有隔离）**。

### 1.3 速率 / 帧格式 / 流控（"固定 4800、8N2"是被传错的）

FTDX9000 的 CAT 参数在**菜单 001–176（`EX` 命令可读写）**里，官方菜单表明确列出：

- **CAT BAUD RATE**：`0: 4800 bps / 1: 9600 bps / 2: 19200 bps / 3: 38400 bps`
- **CAT TIME-OUT TIMER**：`0: 10 msec / 1: 100 msec / 2: 1000 msec / 3: 3000 msec`
- **CAT RTS PORT**：`0: OFF / 1: ON`
- **CAT DATA INDICATOR**：`0: OFF / 1: ON`

[来源: https://ia801508.us.archive.org/5/items/FTDX9000_PEP9000_CAT_MANUAL_EH010H121/FTDX9000_PEP9000_CAT_MANUAL_EH010H121_djvu.txt] `[官方文档]`

- **波特率不是固定 4800**：菜单可选 4800/9600/19200/38400，出厂默认 4800。Hamlib 亦注明 `.serial_rate_min = 4800, /* Default rate per manual */`。
  [来源: https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/ft9000.c] `[实机代码]`
- **8N2 还是 8N1：官方两本 CAT 手册都没有写帧格式**。Hamlib 明确写它是"猜的"：
  `.serial_stop_bits = 2, /* Assumed since manual makes no mention */`、`.serial_parity = RIG_PARITY_NONE`、`.serial_data_bits = 8`
  [来源: https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/ft9000.c] `[实机代码]`
  而 flrig（另一套在真机上跑了很多年的实现）用的是 **1 个停止位**：`stopbits = 1;`
  [来源: https://raw.githubusercontent.com/w1hkj/flrig/master/src/rigs/yaesu/FTdx9000.cxx] `[实机代码]`
  → 两个实现都能work ⇒ `[推断]` 停止位在实际上不敏感（8N1/8N2 都能通），**"必须 8N2"是传说，无一手证据**。
- **RTS/CTS 硬件流控：建议开，且官方给了硬件依据**（pin7/8 有明确定义 + 菜单 CAT RTS PORT）。两个实现都默认开硬件流控：
  Hamlib `.serial_handshake = RIG_HANDSHAKE_HARDWARE` [来源: https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/ft9000.c]；
  flrig `serial_rtscts = true; serial_rtsplus = false;` [来源: https://raw.githubusercontent.com/w1hkj/flrig/master/src/rigs/yaesu/FTdx9000.cxx] `[实机代码]`
  → 结论：**不是"必须"，但推荐**；不开也能跑（flrig 里 rtscts 只是开关），高速率/长线时开着更稳 `[推断]`。

### 1.4 上电与 AI 模式（FTDX9000 侧没有额外仪式）

- FTDX9000 有 `PS`（POWER SWITCH）命令：`P1 0: POWER "OFF" / 1: POWER "ON"`，官方**未附加**任何"先发 dummy、等 1 秒、2 秒内重发"的注记（对比 FTDX101 见 §2.2）。
  [来源: https://ia801508.us.archive.org/5/items/FTDX9000_PEP9000_CAT_MANUAL_EH010H121/FTDX9000_PEP9000_CAT_MANUAL_EH010H121_djvu.txt] `[官方文档]`
- `AI`（AUTO INFORMATION）存在，官方注记只有一条：`This parameter is set to "0" (OFF) automatically when the transceiver is turned OFF.`
  同来源 `[官方文档]`。注意：FTDX9000 **没有**"AI 只能在 USB 下用"的限制（它没有 USB 口），见 §2.5 对比。
- 空口期（Hamlib 打开端口时）会先 `AI;` 关掉自动上报、再取 `ID;`，注释写着 "Currently we cannot cope with AI mode so turn it off in case last client left it on" → **AI 打开后数据洪泛会让主机软件失去帧同步**。
  [来源: https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/newcat.c] `[实机代码]`

### 1.5 与功放/天调共用 CAT（VL-1000 / Quadra 类）

- FTDX9000 后背板**有独立的 LINEAR（band data）接口**，与 CAT 是分开的两个物理口（官方后视图上 CAT 与 LINEAR 并列标注）。
  [来源: https://archive.org/download/FTDX9000_PEP9000_CAT_MANUAL_EH010H121/page/n1_w1400.jpg] `[官方文档]`
- `[推断]` 因此 FTDX9000 接 Yaesu Quadra VL-1000 这类需要 **BCD band data** 的功放时，走 LINEAR 口，**不占用 CAT**，CAT 可继续给电脑用；这是与 FTDX101 的结构性差别（FTDX101 没有 band data 口）。
- **VL-1000 的具体接线/菜单设置（如 LINEAR 使能项）本次未取得官方原文 → 未证实**（archive.org 上未检索到 VL-1000/Quadra 手册，通用搜索引擎在本环境全部不可用，见文末）。

---

## 2. FTDX101MP / FTDX101D RS-232C 与 USB 物理层

### 2.1 两条独立路径：USB（双虚拟 COM）+ RS-232C

> "The FTDX101MP/FTDX101D transceiver has a **built-in USB to Dual UART Bridge**, allowing direct connection from the rear-panel USB jack to the USB jack of a computer **without the need for an interface device**."
> "To connect to a PC using a USB cable, a **Virtual COM port driver** must be installed on the PC. Visit the Yaesu website…"

[来源: https://ia903200.us.archive.org/5/items/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/FTDX101MP_D_CAT_OM_ENG_2308-L_djvu.txt] `[官方文档]`

官方给的设备管理器实测字符串（手册截图）：

```
Silicon Labs Dual CP210x USB to UART Bridge: Enhanced COM Port (COM5)
Silicon Labs Dual CP210x USB to UART Bridge: Standard COM Port (COM6)
```

- **Enhanced COM Port = CAT 通信（频率/模式设置）+ 固件升级**
- **Standard COM Port = TX 控制（PTT、CW Keying、数字模式）**
- "(The number in the "(COM**)" portion may vary from computer to computer.)"

同来源 `[官方文档]`
→ 芯片型号：手册只写 "Dual UART Bridge"，设备管理器中是 **Silicon Labs "Dual CP210x"**（即双 UART 的 CP2105 家族）。`[推断]` 具体料号 CP2105 属社区/常识，**手册未写死料号 —— 标注未证实**。

- 两个虚拟口**可同时使用**（官方："use the two confirmed COM port numbers for each software function… CW keying, digital communication, etc. can be performed simultaneously"）。同来源 `[官方文档]`
- **官方警告（真机上真会出事）**：
  - "If a '!' or 'X' is displayed for the port on the Device Manager, uninstall and reinstall the virtual COM driver."
  - "**If a transceiver with a different serial number is connected and turned on, different COM port numbers will be assigned to it**" → 换机/换 USB 口后 COM 号会变。
  - "**When using the USB cable for TX control, the transceiver may switch to the transmit mode when the computer is started.**"（开机瞬间可能误发射！）
  - "Always close the application on the computer before disconnecting the USB cable."
  同来源 `[官方文档]`

### 2.2 RS-232C：同样是内置电平转换 + 直通线，但**功能被砍**

> "The FTDX101MP/FTDX101D transceiver has a **built-in level converter**, allowing direct connection from the rear-panel RS-232C jack to the serial port of your computer without the need of any external boxes."
> "Purchase a **standard serial cable (not the so-called "null modem" type)**…"

[来源: https://ia903200.us.archive.org/5/items/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/FTDX101MP_D_CAT_OM_ENG_2308-L_djvu.txt] `[官方文档]`（同页图像：https://archive.org/download/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/page/n3_w1400.jpg）

官方引脚表（手册第 3 页）：

| Pin | 名称 | I/O | 说明 |
|---|---|---|---|
| 1 | N/A | — | — |
| 2 | SERIAL OUT | Output | 电台→电脑 |
| 3 | SERIAL IN | Input | 电脑→电台 |
| 4 | N/A | — | — |
| 5 | GND | — | 信号地 |
| 6 | N/A | — | — |
| 7 | RTS | **—**（空） | **功能栏为空** |
| 8 | CTS | **—**（空） | **功能栏为空** |
| 9 | N/A | — | — |

[来源: https://archive.org/download/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/page/n3_w1400.jpg] `[官方文档]`

- **与 FTDX9000 的最大物理层差异**：FTDX9000 的 pin7/8 是有定义、有方向的 RTS/CTS（见 §1.2）；FTDX101 的 pin7/8 在官方表里**留空**。`[推断]` ⇒ FTDX101 的 RS-232C **不做硬件流控**；菜单里的 `CAT RTS` 只作用于 **USB Enhanced 口**。若你的软件在 RS-232C 上打开 RTS/CTS 握手，很可能无效甚至收不到数据（取决于驱动行为）。
- 图形公母：FTDX101 手册同一张 DB-9 图把 ①~⑤ 画在**上排、①在左**，与 FTDX9000 的图**互为镜像**（见 §1.2）。→ 两机连接器公母可能不同，**以实物为准（未证实）**；买线前请先看机器上的 9 针是"针"还是"孔"。

**RS-232C 两个硬限制（官方明文，非常重要）：**

1. > "When using an RS-232C cable, the **`PS` command (POWER SWITCH) is not available**, so the transceiver **cannot be turned ON with the CAT command**."
2. > "The **RS-232C jack cannot be used when the external antenna tuner is selected** on the menu mode 'OPERATION SETTING' → 'GENERAL' → 'TUNER SELECT'."（EXT1/EXT2/EXT3 任一即失去 RS-232C）

[来源: https://ia903200.us.archive.org/5/items/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/FTDX101MP_D_CAT_OM_ENG_2308-L_djvu.txt] `[官方文档]`
→ 第 2 条说明 **RS-232C 口与外部天调控制共用**：接了外部天调就没有 CAT 串口。这与 FTDX9000 用独立 LINEAR 口的分工完全不同。

### 2.3 `PS`（上电）命令的官方怪癖

> "This command requires **dummy data be initially sent**. Then after **one second and before two seconds** the command is sent. (For example, Send **"PS1;"** command, **wait 1 second**, and then **Send "PS1;" command again within 2 seconds**.)"

[来源: https://archive.org/download/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/page/n19_w1400.jpg] `[官方文档]`
→ 即：先发一次（当"dummy"），约 1 s 后再发一次（2 s 内）。只发一次多半不生效。**这解释了大量"PS 命令发了没反应"的现场抱怨。**

### 2.4 菜单：真正存在的 CAT 相关项（"CAT-1/CAT-2/CAT-3"不存在）

官方菜单表（Table 2，OPERATION SETTING → GENERAL）逐项：

| 菜单号 | 项目 | 取值 |
|---|---|---|
| 09 | ANT3 SELECT | 0:TRX / 1: RX ANT |
| 10 | NB WIDTH | 0:1ms / 1:3ms / 2:10ms |
| 13 | RF/SQL VR | 0:RF / 1: SQL |
| 14 | **TUNER SELECT** | 0:INT / 1:EXT1 / 2:EXT2 / 3:EXT3 |
| 15 | **232C RATE** | 0: 4800 / 1: 9600 / 2: 19200 / 3: 38400 bps |
| 16 | **232C TIME OUT TIMER** | 0: 10 msec / 1: 100 / 2: 1000 / 3: 3000 msec |
| 17 | **CAT RATE** | 0: 4800 / 1: 9600 / 2: 19200 / 3: 38400 bps |
| 18 | **CAT TIME OUT TIMER** | 0: 10 msec / 1: 100 / 2: 1000 / 3: 3000 msec |
| 19 | **CAT RTS** | 0: DISABLE / 1: ENABLE |

[来源: https://ia903200.us.archive.org/5/items/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/FTDX101MP_D_CAT_OM_ENG_2308-L_djvu.txt] `[官方文档]`

- **`CAT RATE` / `CAT TIME OUT TIMER` / `CAT RTS` 只服务 USB（Enhanced 口）；`232C RATE` / `232C TIME OUT TIMER` 服务 RS-232C。** 两套参数彼此独立。
- 出厂默认（日文版 CAT OM 原文）：**USB 38400 bps，RS-232C 4800 bps**；TIME OUT 出厂 10 msec。
  [来源: https://ia903204.us.archive.org/12/items/yaesu_FTDX101_CAT_OM_JPN_2308-J/FTDX101_CAT_OM_JPN_2308-J_djvu.txt] `[官方文档]`
- **"CAT-1 / CAT-2 / CAT-3" 这一菜单项在 FTDX101 的官方 CAT 手册菜单树里不存在**（GENERAL 段只有上面这些）。`[未证实]` 该说法可能是把别的机型/别的厂商概念混进来，或指"三个可用端点：USB-Enhanced(CAT)、USB-Standard(TX 控制)、RS-232C"。**不要按 CAT-1/2/3 去找菜单。**

### 2.5 FTDX101 的 `AI` 只能在 USB 下用

> "NOTE: The **`AI` command is available only when PC is connected with USB cable.**"
> "This parameter is set to '0' (OFF) automatically when the transceiver is turned 'OFF.'"

[来源: https://ia903200.us.archive.org/5/items/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/FTDX101MP_D_CAT_OM_ENG_2308-L_djvu.txt] `[官方文档]`
→ **在 RS-232C 上做 AI 自动上报（被动监听/频谱同步类软件）在 FTDX101 上不可行**；这是与 FTDX9000（无此限制）的硬性行为差异。

---

## 3. 两机命令帧/字段格式的官方对照（"帧长不同"的真凭据）

| 项目 | FTDX9000 | FTDX101MP/D | 证据 |
|---|---|---|---|
| FA 示例 | `FA14250000;`（**8 位**） | `FA014250000;`（**9 位**，前导 0） | 两份官方手册首页示例 |
| FA 参数范围 | `00300000 - 60000000`（Hz） | `000030000 - 075000000`（Hz） | 同上 |
| Clarifier 偏移 | `0000 - 9999`（Hz） | `0000 - 9990`（**10 Hz 步进**） | 同上 |
| 结束符 | `;`（必须） | `;`（必须） | 同上 |
| 参数占位 | 不适用位用任意字符填充（除 00–1Fh 与 `;`） | 同 | 同上 |
| `ID` 回答 | `0101`=9000D / `0102`=9000Contest / `0103`=9000MP | `0681`=101D / `0682`=101MP | 同上 |
| `VS`（VFO SELECT） | **早期固件无此命令** | 有 | Hamlib: `.set_vfo` 在 "FTDX9000 Old" 里被注释掉，注 "old FTDX9000 does not have VS command" |

[来源（FTDX9000）: https://ia801508.us.archive.org/5/items/FTDX9000_PEP9000_CAT_MANUAL_EH010H121/FTDX9000_PEP9000_CAT_MANUAL_EH010H121_djvu.txt]
[来源（FTDX101）: https://ia903200.us.archive.org/5/items/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/FTDX101MP_D_CAT_OM_ENG_2308-L_djvu.txt]
[来源（VS 差异）: https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/ft9000.c] `[官方文档]`+`[实机代码]`

- 两机 SUB/MAIN 选择方式一致：命令里 **`P1 0 = MAIN(VFO-A) / 1 = SUB(VFO-B)`**；`IF`（主）与 `OI`（副）成对；`FA`/`FB` 分别取主/副频率。差异在**字段位数**（上面的 8/9 位）而非命令名。[来源: 同两份手册] `[官方文档]`
- 因此：**"FTDX9000 命令帧比 FTDX101 短"是官方事实（8 位 vs 9 位频率域），但不存在"FTDX9000 返回 5 字节且无 `;`"这回事**（见 §5）。

---

## 4. 共享坑（两机通用，实测/实现级）

1. **`?;` 拒绝响应必须被消费，否则整条串口错位。**
   "When a radio rejects an AC command with `?;`, the NewCAT validation path previously returned success **without reading that response**. The rejection was then **consumed by the next CAT transaction, desynchronizing the connection**."
   [来源: https://github.com/Hamlib/Hamlib/issues/2132] `[实机日志/issue]`
   → 任何自己写 CAT 的程序：**发命令后必须读走应答（含 `?;`），否则下一条命令的返回会对不上。**
2. **`CAT TIME OUT TIMER` 出厂 10 ms 太小会出问题（电台侧 TOT）。**
   Hamlib 注释："some rigs have a **CAT TOT timeout that defaults to 10ms** … **10ms seemed problematic** on some rigs/computers"，随后把超时提到 100 ms，并对 FT-2000/FT-991/FTDX10 等下发 `EX` 改菜单值。
   [来源: https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/newcat.c] `[实机代码]`
   → 现场处置：把 `CAT TIME OUT TIMER`/`232C TIME OUT TIMER` 从 10 msec 改成 100 msec 或 1000 msec。
3. **关机状态下发命令会卡很久（FTDX101 实测 30–60 s）。**
   "FTDX101 rig open (and any command) takes VERY long (**30-60s**) to time out when the rig is powered off."… 修复项 "EPOWER response causing rig to be re-opened… because of Yaesu newcat **ID queries for every single command**"。
   [来源: https://github.com/Hamlib/Hamlib/issues/1104] `[实机日志/issue]`
   → 现场处置：软件端把 retry 设 0、timeout 设短；否则"电台没开"表现为程序假死。
4. **AI1 打开后是持续数据流**：主机若按"发一条读一条"的模型写，会在流里丢帧。Hamlib 打开端口时**先强制 `AI;` 关掉**。
   [来源: https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/newcat.c]（"Currently we cannot cope with AI mode so turn it off in case last client left it on"）`[实机代码]`
   另有"用 AI1 被动收频率/模式、停止轮询"的需求讨论：[来源: https://github.com/Hamlib/Hamlib/issues/1099] `[实机日志/issue]`
5. **RIT/XIT 的隐藏耦合**：Yaesu 机"只要把偏移设成非零，就认为你要开 RIT/XIT"；Hamlib 因此去掉了自动 `RT1/XT1`。
   [来源: https://github.com/Hamlib/Hamlib/issues/423] `[实机日志/issue]`
6. **Yaesu 拒绝公开 `RM`（读表头）返回值的物理量纲**（官方回信原文）："Our radio's CAT manual contains the CAT information that Yaesu engineers are comfortable publishing."
   [来源: https://github.com/Hamlib/Hamlib/issues/423] `[实机日志/issue]`
   → 表头读数只能靠实测标定（S 表/SWR 非线性）。
7. **FTDX101 部分表的返回比老机型多 1 字节**："Some rigs like **FTDX101 have 6-byte return** so we just truncate"（`RI`/`RM` 等电平类）。
   [来源: https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/newcat.c] `[实机代码]`
   → 这也是"两机帧长不同"的一个真实落点：**FTDX101 的某些 answer 比 FTDX9000 长 1 字节**。
8. **`AI;`/`ID;` 的同步差异**：FT-891 用 `ID;` 做"发完等下一条"的同步，而 **FT-9000 用 `AI;`**。
   [来源: https://github.com/Hamlib/Hamlib/issues/2132] `[实机代码]`

---

## 5. 明确冲突或有争议的说法

| 说法 | 判定 | 依据 |
|---|---|---|
| "FTDX9000 波特率固定 4800" | **错**。菜单 CAT BAUD RATE 四项可选，出厂 4800 | `[官方文档]` FTDX9000 CAT 手册菜单表 |
| "必须 8N2" | **无官方依据**。手册不写帧格式；Hamlib 用 8N2（自注"assumed"），flrig 用 8N1，两者都在真机跑 | `[实机代码]` hamlib/ft9000.c、flrig/FTdx9000.cxx |
| "必须 null-modem（2-3、7-8 交换）" | **错，必须直通**。官方明文 not null-modem；电台 pin2=OUT/pin3=IN 已自带交叉 | `[官方文档]`+`[推断]` |
| "老 Yaesu 都要 RTS/CTS 硬件流控" | **FTDX9000：有硬件支持、推荐开（不是必须）**；**FTDX101 的 RS-232C：pin7/8 官方留空，实际不做硬件流控** | `[官方文档]` 两份手册引脚表 |
| "FTDX9000 某些命令返回定长 5 字节、不带 `;`" | **未证实，且很可能机型混淆**。FTDX9000 CAT 是纯 ASCII、必须以 `;` 收尾；**5 字节定长无结束符是 FT-990/FT-1000 那一代"旧二进制 CAT"**（Hamlib `ft990.c` 里帧就是 5 字节，如 `{0,0,0,0,0xfa}`）。本次**没有**找到任何 FTDX9000 的 hex dump 支持该说法 | `[官方文档]`+`[实机代码]` https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/ft990.c |
| "FTDX101 有 CAT-1/CAT-2/CAT-3 菜单" | **未证实**，官方菜单树里没有；实际是 USB-Enhanced / USB-Standard / RS-232C 三个端点 + `CAT RATE`/`CAT RTS`/`232C RATE` 三组参数 | `[官方文档]` |
| "USB 与 RS-232C 互斥" | **未证实**。官方只声明 **RS-232C 与外部天调（TUNER SELECT≠INT）互斥**；未声明 USB 与 RS-232C 互斥 | `[官方文档]` |
| "两机 DB-9 公母相同" | **存疑**。两份手册的 DB-9 编号图互为镜像（①在下右 vs ①在上左），推测一母一公；**无文字说明，需看实物** | `[推断]`（图：n1_w1400.jpg / n3_w1400.jpg） |
| "CAT 口有光耦隔离" | **未证实**。两机官方文档均未提隔离 | — |

---

## 6. 未能证实的清单（不得当结论用）

1. CT-62 的内部电平/芯片规格（本文只证明"FTDX9000/FTDX101 不需要外部转换盒"）。
2. 两机 DB-9 的公母（只有图面推断）。
3. 是否光耦隔离。
4. "CAT-1/CAT-2/CAT-3" 的来源。
5. VL-1000/Quadra 在 FTDX9000 / FTDX101 上的具体接线与菜单（未取到 VL-1000 手册）。
6. **社区 hex dump / 串口抓包原文**：本次**没有取到**。groups.io、reddit、eHam、QRZ 在本环境被 Cloudflare/登录墙拦截（详见 §7）。凡"某帖子贴过 hex"的说法，本文一律不引用。

---

## 7. 检索条件与局限（可复现）

- 本会话 `web_search` 工具**不可用**（缺 API key 直接报错）。
- 以下搜索引擎在本机均被拦截：DuckDuckGo（bot captcha）、Brave（HTTP 429）、Bing（返回无关结果/区域污染）、Mojeek（JS 挑战）、Startpage/searx（Anubis 挑战）、Yandex（302）、`r.jina.ai` 代理（403）。
- 可用的两条通道：① `web_fetch`/`curl` 直取已知 URL（archive.org、raw.githubusercontent.com、GitHub API、dxengineering）；② **archive.org advancedsearch API**（可检索 Yaesu 官方手册全集）。
- 社区平台可达性：`groups.io`（返回空 probe 页）、`old.reddit.com`（跳登录）、`eham.net`（Cloudflare 403）、QRZ（需登录）→ **论坛一手材料本次不可得**。
- 因此本文的"实机"证据 = Hamlib / flrig 源码注释 + Hamlib issue 里开发者贴的真机行为与 Yaesu 官方回信；不含论坛口述。

### 一手材料 URL 汇总

| 材料 | URL |
|---|---|
| FTDX9000 CAT Operation Reference（2008，EH010H121）全文 OCR | https://ia801508.us.archive.org/5/items/FTDX9000_PEP9000_CAT_MANUAL_EH010H121/FTDX9000_PEP9000_CAT_MANUAL_EH010H121_djvu.txt |
| 同上，第 1 页图像（引脚表 + 后视图） | https://archive.org/download/FTDX9000_PEP9000_CAT_MANUAL_EH010H121/page/n1_w1400.jpg |
| FTDX9000 CAT Manual（2005 版，item） | https://archive.org/details/FTDX9000_CAT_MANUAL |
| FTDX101MP/D CAT Operation Reference（EN，2308-L）全文 | https://ia903200.us.archive.org/5/items/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/FTDX101MP_D_CAT_OM_ENG_2308-L_djvu.txt |
| 同上，第 3 页图像（RS-232C 引脚表 / 天调互斥 / PS 不可用） | https://archive.org/download/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/page/n3_w1400.jpg |
| 同上，第 19 页图像（PS dummy + 1~2 秒重发） | https://archive.org/download/yaesu_FTDX101MP_D_CAT_OM_ENG_2308-L/page/n19_w1400.jpg |
| FTDX101 CAT OM（日文 2308-J，含出厂波特率） | https://ia903204.us.archive.org/12/items/yaesu_FTDX101_CAT_OM_JPN_2308-J/FTDX101_CAT_OM_JPN_2308-J_djvu.txt |
| Hamlib ft9000.c（8N2/4800/HW 流控/无 VS 的老机） | https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/ft9000.c |
| Hamlib ftdx101.c（4800–38400 / 8N2 / HW 流控） | https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/ftdx101.c |
| Hamlib newcat.c（AI 关闭、CAT TOT 10ms、FTDX101 6 字节返回） | https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/newcat.c |
| Hamlib ft990.c（旧二进制 5 字节 CAT 帧） | https://raw.githubusercontent.com/Hamlib/Hamlib/master/rigs/yaesu/ft990.c |
| flrig FTdx9000.cxx（stopbits=1、rtscts=true） | https://raw.githubusercontent.com/w1hkj/flrig/master/src/rigs/yaesu/FTdx9000.cxx |
| flrig FTdx101D.cxx（stopbits=1、rtscts=true） | https://raw.githubusercontent.com/w1hkj/flrig/master/src/rigs/yaesu/FTdx101D.cxx |
| Hamlib issue #1104（关机后 30–60 s 超时） | https://github.com/Hamlib/Hamlib/issues/1104 |
| Hamlib issue #423（FTDX101 控制问题清单、Yaesu 拒答 RM 量纲） | https://github.com/Hamlib/Hamlib/issues/423 |
| Hamlib issue #2132（`?;` 未读导致错位、FT-9000 用 AI; 同步） | https://github.com/Hamlib/Hamlib/issues/2132 |
| Hamlib issue #1099（AI1 被动接收需求） | https://github.com/Hamlib/Hamlib/issues/1099 |
