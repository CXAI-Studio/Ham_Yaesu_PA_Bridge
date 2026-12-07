# Yaesu FTDX9000 系列 CAT（RS-232C）协议逆向分析

> 本文所有结论均来自本目录下的原始 PDF，逐条标注**印刷页码**（printed page）。
> 引用格式：`【CAT书 p.N】` = *FT DX 9000 SERIES CAT OPERATION REFERENCE*（EH010H121, Copyright 2008, 20 页 PDF，印刷页 1–18 + 版权页 + 封底）；
> `【OM p.N】` = *FT DX 9000D OPERATION MANUAL*（EH010H204，168 页 PDF）。
> PDF 物理页 = 印刷页 + 1（CAT 书）；OM 亦为 +1。
> 凡原始文档没有写的，明确标 **未找到**，不做推测填充。

---

## 0. 原始文件清单（本目录）

| 文件 | 说明 |
|---|---|
| `FTDX9000_PEP9000_CAT_MANUAL_EH010H121.pdf` | **主权威文档**：官方 CAT Operation Reference Book，EH010H121，Copyright 2008，20 页，**有文本层**（pdftotext -layout 正常） |
| `FTDX9000_CAT_MANUAL_061505_yaesu.pdf` | 官方旧版 CAT 章节，EH010H120，Copyright 2005，10 页，页眉为 "FTDX9000 OPERATING MANUAL"，**有文本层**（= 父 agent 的 `FTDX9000_CAT_arhive.pdf`，md5 完全相同：`4b4110e6ef5beccbd0381c6211e726b6`） |
| `FTDX9000D_OM_USA_EXP_EU_ENG_EH010H204.pdf` | 官方 FTDX9000D 操作手册，168 页，**有文本层**；含 RS-232C/CAT 菜单项与规格 |
| `p01_catjack.png` / `p11_IF.png` / `p07_menu.png` | 对 CAT 书 p.1（引脚表）、p.11（IF 帧）、p.7（菜单表 Table 1）以 190 dpi 渲染的核对图 |

两份 CAT 文档的差异见 §9。下文除特别说明，页码均指 **EH010H121（2008）**。

---

## 1. 物理层（RS-232C）

### 1.1 接口形态与电气

- 机背为 **9 针 D-sub（DB-9）** 串口，官方原文：
  > "This 9-pin serial DB-9 jack allows external computer control of the FT DX 9000D. Connect a serial cable here and to the RS-232C COM port on your personal computer (no external interface is required)." 【OM p.38】
- 机内已含电平转换器（即 RS-232C 收发器），**无需外部接口盒**：
  > "The FT DX 9000 series has a built-in level converter, allowing direct connection from the rear-panel CAT jack to the serial port of your computer without the need of any external boxes." 【CAT书 p.1】
- **是否光电隔离：未找到**（两份 CAT 文档、OM 均未提及 opto-isolator / isolation / galvanic）。只说了 "level converter"。
- **公/母头：文档只写 "9-pin … DB-9 jack"，未明确针/孔**（p.1 的图只给出 1–9 脚编号）。→ 待确认（实物为机背 D-sub 母座，但文档未写，不作断言）。
- 电平：文档未写 V.28/±V 具体数值。**未找到**。

### 1.2 引脚定义（CAT 书 p.1 原表，已用 190dpi 渲图核对）

| Pin | 名称 | I/O（相对电台） | 原文功能 |
|---|---|---|---|
| 1 | N/A | — | — |
| 2 | SERIAL OUT | Output | "Outputs the Serial Data from the transceiver to the computer." |
| 3 | SERIAL IN | Input | "Inputs the Serial Data from the computer to the transceiver." |
| 4 | N/A | — | — |
| 5 | GND | — | "Signal Ground" |
| 6 | N/A | — | — |
| 7 | RTS | **Input** | "When the computer is not ready to receive data, this port goes to "L" for inhibit the transmit data from the transceiver." |
| 8 | CTS | **Output** | "When the transceiver is not ready to receive data, this port goes to "L" for inhibit the transmit data from the computer." |
| 9 | N/A | — | — |

要点：**只有 2(RX)/3(TX)/5(GND) 是数据线，7/8 是硬件流控**，1/4/6/9 全部悬空。没有 DTR/DSR/DCD。

### 1.3 线缆

> "Purchase a standard serial cable (not the so-called "null modem" type), ensuring it has the correct gender and number of pins (some serial COM port connectors use a 9-pin rather than 25-pin configuration)." 【CAT书 p.1】

图注写作 `RS-232C "Straght" Cable`（原文拼写错误，应为 Straight）。**即：用直连（straight-through）延长线，不要零调制解调器交叉线**；因为机内已做 DTE/DCE 交叉（电台 2 脚是输出、3 脚是输入，与 PC 的 9 针 COM 口正好对应）。

### 1.4 串口参数（波特率/位宽/校验/流控）

| 项目 | 结论 | 出处 |
|---|---|---|
| 波特率 | **可选**：4800 / 9600 / 19200 / 38400 bps；**出厂默认 4800 bps** | 【OM p.148】menu 034 CAT RATE：“Available Values: 4800/9600/19200/38400 bps / Default Setting: 4800 bps”；【CAT书 p.7】Table 1 行 033：“0: 4800 bps 1: 9600 bps 2: 19200 bps 3: 38400 bps” |
| 数据位 / 停止位 / 校验 | **未找到**（两份 CAT 文档与 OM 全文均无 "8N2"、"parity"、"stop bit"、"data bit" 字样） | grep 全库确认 |
| 硬件流控 RTS/CTS | **支持**，且默认为**启用** | 【OM p.149】menu 036 CAT RTS：“Function: Enables/Disables the RTS port of the CAT jack. Available Values: DISABLE/ENABLE. **Default Setting: ENABLE**”；【CAT书 p.7】行 035：“0: OFF 1: ON” |
| XON/XOFF 软件流控 | **未找到** | — |
| 字符超时（"CAT 超时定时器"） | 10 / 100 / 1000 / 3000 msec，**默认 10 msec**；超时后"关闭 CAT 数据输入" | 【OM p.148】menu 035：“The Time-Out Timer shuts off the CAT data input after the continuous transmission of the programmed time.”；【CAT书 p.7】行 034：“0: 10 msec 1: 100 msec 2: 1000 msec 3: 3000 msec” |

> 工程含义（据上述原文推得，非文档直述）：主机若在 10 ms 内不能把一个命令帧发完（4800 bps 下 1 字节≈2.08 ms，IF 帧 27 B 回传≈56 ms），电台可能丢弃输入；实现时建议把 menu 035 调到 1000 ms 或更高。

### 1.5 机内菜单相关项（全部集中在 GENERAL 组）

| 菜单号 | 名称 | 取值 | 默认 | 出处 |
|---|---|---|---|---|
| 034 | CAT RATE | 4800/9600/19200/38400 bps | 4800 bps |【OM p.148】/【CAT书 p.7】033 |
| 035 | CAT TIME OUT TIMER | 10/100/1000/3000 msec | 10 msec |【OM p.148】/【CAT书 p.7】034 |
| 036 | CAT RTS | DISABLE/ENABLE | ENABLE |【OM p.149】/【CAT书 p.7】035 |
| 037 | CAT DATA INDICATOR | DISABLE/ENABLE（[CS] 键左侧 Data LED 随 CAT 命令闪烁） | ENABLE |【OM p.149】/【CAT书 p.7】036 |

**"必须切到 CAT 模式"：未找到。** FTDX9000 没有 FT-817/857 那种 CAT/LINEAR 拨动开关，文档也没有任何"切到 CAT 模式"的步骤，只要能连上串口即可（唯一的例外是 RTS 端口需 ENABLE）。CAT 书上没有任何"打开 CAT 功能"的命令（无 `CAT ON` 之类）。

---

## 2. 帧格式

### 2.1 基本结构

> "A computer control command is composed of an **alphabetical command**, various **parameters**, and the **terminator** that signals the end of the control command." 【CAT书 p.2】

- **opcode 是 2 个 ASCII 字母**（不是 1 字节二进制）：
  > "A command consists of 2 alphabetical characters. **You may use either lower or upper case characters.**" 【CAT书 p.2】
- **终止符必须是 `;`（0x3B）**：
  > "To signal the end of a command, it is necessary to use a semicolon (;). **The digit where this special character must appear differs depending on the command used.**" 【CAT书 p.2】
- **命令长度不固定**：由 opcode + 各命令固定的参数字节数 + `;` 决定。实测范围（按本书帧图逐格数）：`MD` = 5 B（`MD00;`）、`ID` = 7 B、`IS` = 10 B、`FA`/`FB` = **11 B**、`IF`/`OI`/`MR`/`MW` = **27 B**、`KM` 长报文最多 53 B。命令表里用 `1 2 3 … 10` / `11 … 20` / `21 … 30` 的方格标注每个字节位置（p.4–p.18）。
- 参数编码：**ASCII 十进制、定长、左补 0**（如 `FA14250000;`）；需要符号时**符号字符计入参数宽度**（如 `IS0+1000` 中 `+`/`-` 占 1 位，p.11）。频段/模式等枚举用 ASCII 数字或大写字母（`A`–`D`，见 IF 的 MODE 字段）。
- **参数位宽不可错**，文档给了 4 个反面例子（p.2）：
  > 正确 `IS0+1000`；错 `IS01000;`（"Not enough parameters specified (No direction (+) given for the IF shift)"）、`IS0+100`（"Not enough digits"）、`IS0_+_1000;`（"Unnecessary characters between parameters"）、`IS0+10000;`（"Too many digits"）
- **填充规则**（对"该机不适用"的参数位）：
  > "Note: If a particular parameter is not applicable to the FT DX 9000, the parameter digits should be filled using **any character except the ASCII control codes (00 to 1Fh) and the terminator (;)**." 【CAT书 p.2】

### 2.2 Set / Read / Answer 三种命令

> "There is three for the FT DX 9000 Command as shown below:"（原文语法错误，p.2）
> - "**Set command**: Set a particular condition (to the FT DX 9000)"
> - "**Read command**: Reads an answer (from the FT DX 9000)"
> - "**Answer command**: Transmits a condition (from the FT DX 9000)"

例（p.2）：
```
电脑 → 电台  "FA14250000;"   (Set)
电脑 → 电台  "FA;"           (Read)   ← 2 字母 + ';'，共 3 字节
电台 → 电脑  "FA14250000;"   (Answer)
```
**读命令 = 2 字母 + `;`（共 3 字节）**；写命令按各表补齐参数。**该机是"问答式"：读或写之后电台都以完整帧回应（Answer）**——每条命令的帧图都同时列出 Set / Read / Answer 三行，Answer 行永远是完整参数帧（p.4–p.18）。文档**没有**说明"写命令不应答"，也没有广播式主动上报（除 AI 打开时，见 §7）。
**是否逐字节回显（echo）：未找到**（文档未提 echo）。

### 2.3 SET/READ/ANS/AI 可用性标志

命令总表（p.3）每行有 4 个 `O/X` 列：`SET / READ / ANS. / AI`。下表中 `O`=支持，`X`=不支持（p.3 原始表；本表按 PDF 文本坐标重建，与 p.3 版面一致）。

---

## 3. 完整命令表（opcode / 功能 / 参数 / 读写 / MAIN-SUB 位 / 页码）

**MAIN/SUB 位说明**：FTDX9000 没有统一的"第二接收机选择位"，而是**在相关命令里把 `P1` 定义为 0=Main(VFO-A)、1=Sub(VFO-B)**；频率则用两个独立 opcode（`FA`=VFO-A、`FB`=VFO-B）。`IF` 只报 VFO-A，`OI` 报 VFO-B。

| opcode | 功能（原文） | 参数格式（Set / Answer） | SET | READ | ANS | AI | MAIN/SUB 位 | 页 |
|---|---|---|---|---|---|---|---|---|
| AB | VFO-A TO VFO-B | `AB;`（无参，动作） | O | X | X | X | — | 4 |
| AC | ANTENNA TUNER CONTROL | `AC P1 P2 P3;` P1/P2=0 fixed；P3 0=OFF 1=ON 2=Tuning Start | O | O | O | O | — | 4 |
| AG | AF GAIN | `AG P1 P2P2P2;` P1 0/1；P2 000-255 | O | O | O | O | **P1** | 4 |
| AI | AUTO INFORMATION | `AI P1;` 0=OFF 1=ON | O | O | O | X | — | 4 |
| AL | AF LIMITER | `AL P1 P2;` P1 0/1；P2 0/1 | O | O | O | O | **P1** | 4 |
| AM | VFO-A TO MEMORY CHANNEL | `AM;` | O | X | X | X | — | 4 |
| AN | ANTENNA NUMBER | Set `AN P1 P2;` P1 0/1；P2 1..4=ANT1-4, 5=ANT RX ／ Ans `AN P1 P3 P4;` P3 1..4, P4 0/1(ANT RX) | O | O | O | O | **P1** | 4 |
| BA | VFO-B TO VFO-A | `BA;` | O | X | X | X | — | 4 |
| BC | AUTO NOTCH | `BC P1 P2;` P1 0/1；P2 0/1 | O | O | O | O | **P1** | 4 |
| BD | BAND DOWN | `BD P1;` P1 0/1 | O | X | X | X | **P1** | 5 |
| BI | BREAK-IN | `BI P1;` 0/1 | O | O | O | O | — | 5 |
| BP | MANUAL NOTCH | `BP P1 P2 P3P3P3;` P1 0/1；P2 0=ON/OFF,1=LEVEL；P3 P2=0→000 OFF/001 ON，P2=1→001-400（×10 Hz） | O | O | O | O | **P1** | 5 |
| BS | BAND SELECT | `BS P1P1;` 00 1.8 / 01 3.5 / 02 5 / 03 7 / 04 10 / 05 14 / 06 18 / 07 21 / 08 24.5 / 09 28 / 10 50 / 11 GEN | O | X | X | X | — | 5 |
| BU | BAND UP | `BU P1;` 0/1 | O | X | X | X | **P1** | 5 |
| BY | BUSY | `BY;` → `BY P1 P2;` P1 Main busy, P2 Sub busy | X | O | O | O | — | 5 |
| CA | CLASS-A | `CA P1 P2P2P2;` P1 0=ON/OFF,1=BIAS；P2 P1=0→000 OFF/001 ON，P1=1→001-255 | O | O | O | O | — | 5 |
| CH | CHANNEL UP/DOWN | `CH P1;` 0=UP 1=DOWN | O | X | X | X | — | 5 |
| CM | ACM | `CM P1;` 0/1 | O | O | O | O | — | 5 |
| CN | CTCSS NUMBER | `CN P1 P2P2;` P1 0/1；P2 00-49 音调号 | O | O | O | O | **P1** | 6 |
| CO | CONTOUR/APF | `CO P1 P2 P3P3;` P1 0/1；P2 0=ON/OFF,1=FREQ；P3 P2=0→00 OFF/01 CONTOUR/02 APF，P2=1→01-40 | O | O | O | O | **P1** | 6 |
| CS | CW SPOT | `CS P1;` 0/1 | O | O | O | O | — | 6 |
| CT | CTCSS | `CT P1 P2;` P1 0/1；P2 0=OFF 1=ENC/DEC 2=ENC | O | O | O | O | **P1** | 6 |
| DA | DIMMER | `DA P1P1 P2P2;` 00-15（VFD）/ 00-15（Meter） | O | O | O | X | — | 6 |
| DN | MIC DOWN | `DN;` | O | X | X | X | — | 6 |
| DP | DISPLAY | `DP P1;` 0 World Clock /1 Band Scope /2 AF Scope /3 Log Book /4 Temp-SWR /5 Rotator /6 Mem CH List | O | O | O | O | — | 6 |
| DS | DIMMER SWITCH | `DS P1;` 0/1 | O | O | O | O | — | 6 |
| ED | ENCODER DOWN | `ED P1 P2P2;` P1 0 MAIN/1 SUB；P2 01-99 steps | O | X | X | X | **P1** | 7 |
| EK | ENT KEY | `EK;` | O | X | X | X | — | 7 |
| EU | ENCODER UP | `EU P1 P2P2;` 同上 | O | X | X | X | **P1** | 7 |
| EX | MENU | `EX P1P1P1 P2…;` P1=001-176 菜单号；P2 长度/取值见 Table 1-3 | O | O | O | O | — | 7–9 |
| FA | FREQUENCY VFO-A | `FA P1×8;` 00300000-60000000 Hz（**11 字节**） | O | O | O | O | —（VFO-A） | 10 |
| FB | FREQUENCY VFO-B | `FB P1×8;` 同上 | O | O | O | O | —（VFO-B） | 10 |
| FK | FUNCTION KEY | `FK P1;` 1-7 = F1-F7 | O | X | X | X | — | 10 |
| FR | FUNCTION RX | `FR P1;` 0 A:RX/B:OFF 1 A:Mute/B:OFF 2 A:RD/B:RX 3 A:Mute/B:RX | O | O | O | O | 隐含（含双通道） | 10 |
| FS | FAST STEP | `FS P1;` 0/1 | O | O | O | O | — | 10 |
| FT | FUNCTION TX | `FT P1;` 0/1=TX 归属切换，2=固定 A，3=固定 B；Ans `FT P2;` | O | O | O | O | 隐含 | 10 |
| GT | AGC FUNCTION | `GT P1 P2;` P1 0/1；P2 0 OFF/1 FAST/2 MID/3 SLOW/4 AUTO；Ans `GT P1 P3;` | O | O | O | O | **P1** | 10 |
| ID | IDENTIFICATION | `ID P1×4;` 0101=FTDX9000D，0102=FTDX9000Contest，0103=FTDX9000MP | X | O | O | X | — | 10 |
| IF | INFORMATION | `IF;` → **27 字节**应答（见 §5） | X | O | O | O | —（VFO-A） | 11 |
| IS | IF-SHIFT | `IS P1 ± P2P2P2P2;` P1 0/1；±1000 Hz | O | O | O | O | **P1** | 11 |
| KC | KEY COMMAND | `KC P1P1 P2;` P1 00=B-DISP OFF/01=VDD/01=BIAS/01=TEMP/01=SWR(Contest/MP)；P2=0 fixed；Ans `KC P1P1 P3;` | O | O | O | O | — | 11 |
| KM | KEYER MEMORY | `KM P1 P2…;` P1 1-5；P2 最多 50 字符（最长 53 B） | O | O | O | X | — | 11 |
| KP | KEY PITCH | `KP P1P1;` 00=300 Hz … 15=1050 Hz | O | O | O | O | — | 11 |
| KR | KEYER | `KR P1;` 0/1 | O | O | O | O | — | 11 |
| KS | KEY SPEED | `KS P1P1P1;` 004-060 WPM | O | O | O | O | — | 11 |
| KY | CW KEYING | `KY P1;` 1-5 Keyer Mem，6-9/A Message Keyer 1-5 | O | X | X | X | — | 11 |
| LK | LOCK | `LK P1;` 0/1 | O | O | O | O | — | 12 |
| LM | LOAD MESSAGE | `LM P1 P2;` P1 0=DVS/1=P.B；P2 分通道 | O | O | O | X | — | 12 |
| MA | MEMORY CHANNEL TO VFO-A | `MA;` | O | X | X | X | — | 12 |
| MC | MEMORY CHANNEL | `MC P1P1P1;` 001-117（001-099 常规，100/101=P1L/U … 116/117=P9L/U） | O | O | O | X | — | 12 |
| MD | OPERATING MODE | `MD P1 P2;` P1 0/1；P2 1 LSB 2 USB 3 CW 4 FM 5 AM 6 FSK(RTTY-LSB) 7 CW-R 8 PKT-L 9 FSK-R A PKT-FM B FM-N C PKT-U | O | O | O | O | **P1** | 12 |
| MG | MIC GAIN | `MG P1P1P1;` 000-255 | O | O | O | O | — | 12 |
| MK | MODE KEY | `MK P1;` 0 LSB 1 USB 2 CW 3 AM 4 FM 5 RTTY 6 PKT | O | X | X | X | — | 12 |
| ML | MONITOR LEVEL | `ML P1 P2P2P2;` P1 0=ON/OFF,1=LEVEL | O | O | O | O | — | 12 |
| MR | MEMORY CHANNEL READ | `MR P1P1P1;` → **27 字节**应答 | X | O | O | X | — | 13 |
| MS | METER SW | `MS P1;` 0 PO 1 MIC 2 IDD 3 SWR 4 COMP | O | O | O | O | — | 13 |
| MW | MEMORY CHANNEL WRITE | `MW P1P1P1 P2×8 …;`（**27 字节**，字段同 IF） | O | X | O | X | — | 13 |
| MX | MOX SET | `MX P1;` 0/1 | O | O | O | O | — | 13 |
| NA | NARROW | `NA P1 P2;` P1 0/1；P2 0/1 | O | O | O | O | **P1** | 13 |
| NB | NOISE BLANKER | `NB P1 P2;` P2 0 OFF/1 ON/2 WIDE ON | O | O | O | O | **P1** | 13 |
| NL | NOISE BLANKER LEVEL | `NL P1 P2P2P2;` 000-255 | O | O | O | O | **P1** | 13 |
| NR | NOISE REDUCTION | `NR P1 P2;` 0/1 | O | O | O | O | **P1** | 13 |
| OI | OPPOSITE BAND INFORMATION | `OI;` → 27 字节（VFO-B，见 §5.2） | X | O | O | X | —（VFO-B） | 15 |
| OS | OFFSET (REPEATER SHIFT) | `OS P1 P2;` P1 0/1；P2 0 Simplex 1 Plus 2 Minus（**FM only**） | O | O | O | O | **P1** | 15 |
| PA | PRE-AMP (IPO) | `PA P1 P2;` P1 0/1；P2 0=IPO ON，1=IPO OFF（**反逻辑**） | O | O | O | O | **P1** | 15 |
| PB | PLAY BACK | `PB P1 P2;` P1 0 DVS/1 P.B；P2 通道 | O | O | O | X | — | 15 |
| PC | POWER CONTROL | `PC P1P1P1;` 000-255 | O | O | O | O | — | 15 |
| PL | SPEECH PROCESSOR LEVEL | `PL P1P1P1;` 000-255 | O | O | O | O | — | 15 |
| PR | SPEECH PROCESSOR | `PR P1;` 0/1 | O | O | O | O | — | 15 |
| PS | POWER SWITCH | `PS P1;` 0/1（原文 "POWER SWITH" 拼写错误） | O | O | O | X | — | 15 |
| QI | QMB STORE | `QI;` | O | X | X | X | — | 16 |
| QR | QMB RECALL | `QR;` | O | X | X | X | — | 16 |
| QS | QUICK SPLIT | `QS;` | O | X | X | X | — | 16 |
| RA | RF ATTENUATOR | `RA P1 P2;` P1 0/1；P2 0 OFF/1 3 dB/2 6 dB/3 12 dB/4 18 dB | O | O | O | O | **P1** | 16 |
| RC | CLAR CLEAR | `RC;` | O | X | X | X | — | 16 |
| RD | CLAR MINUS OFFSET | `RD P1×4;` 0000-9999 Hz | O | X | X | X | — | 16 |
| RF | ROOFING FILTER | `RF P1 P2;` P2 0 AUTO/1 15k/2 6k/3 3k；Ans `RF P1 P3;` P3 1 15k 2 6k 3 3k 4 AUTO-15k 5 AUTO-6k 6 AUTO-3k | O | O | O | O | **P1** | 16 |
| RG | RF GAIN | `RG P1 P2P2P2;` 000-255 | O | O | O | O | **P1** | 16 |
| RI | RADIO INFORMATION | `RI P1;` P1 0 Hi-SWR 1 MIC-EQ 2 CLASS-A 3 REC 4 PLAY 5 DUAL；Ans `RI P1 P2;` P2 0/1 | X | O | O | O | — | 16 |
| RL | NOISE REDUCTION LEVEL | `RL P1 P2P2;` 01-15 | O | O | O | O | **P1** | 17 |
| RM | READ METER | Set `RM P1P1;` P1 00-14 选表头；Ans `RM P1P1 P2P2P2;` P2 000-255 | X* | O | O | O | 含 Main/Sub 表头 | 17 |
| RO | ROTATOR | `RO P1;`；Ans `RO P1 P2P2P2 P3P3P3;` P2 方位 000-450°，P3 速度 000-100% | O | O | O | X | — | 17 |
| RS | RADIO STATUS | `RS;` → `RS P1;` P1 0 NORMAL / 1 MENU / 2 MENU DATA READ | X | O | O | O | — | 17 |
| RT | CLAR | `RT P1;` 0/1（RX Clarifier） | O | O | O | O | — | 17 |
| RU | RX CLARIFIER PLUS OFFSET | `RU P1×4;` 0000-9999 Hz | O | X | X | X | — | 17 |
| SC | SCAN | `SC P1;` 0 OFF/1 UP/2 DOWN | O | O | O | O | — | 17 |
| SD | CW BREAK-IN DELAY | `SD P1×4;` 0000=Full BK，0001-5000 ms | O | O | O | O | — | 17 |
| SF | SUB VFO-B KNOB FUNCTION | `SF P1P1;` 00-10（00 为 Read only） | O | O | O | O | 含 Main/Sub | 17 |
| SH | WIDTH | `SH P1 P2P2;` P2 00-31（16=中心） | O | O | O | O | **P1** | 18 |
| SM | S-METER READING | `SM P1;` → `SM P1 P2P2P2;` P2 000-255 | X | O | O | O | **P1**（0 Main/1 Sub） | 18 |
| SQ | SQUELCH LEVEL | `SQ P1 P2P2P2;` 000-255 | O | O | O | O | **P1** | 18 |
| SV | SWAP VFO | `SV;` | O | X | X | X | — | 18 |
| TS | TXW | `TS P1;` 0/1 | O | O | O | O | — | 18 |
| TX | TX SET | `TX P1;` 0 RADIO TX OFF/CAT TX OFF，1 RADIO OFF/CAT ON，2 RADIO ON/CAT OFF(Answer) | O | O | O | O | — | 18 |
| UL | PLL UNLOCK STATUS | `UL;` → `UL P1;` 0 Lock/1 Unlock | X | O | O | O | — | 18 |
| UP | UP | `UP;`（MIC UP 键） | O | X | X | X | — | 18 |
| VD | VOX DELAY TIME | `VD P1×4;` 0000-5000 ms（20 ms 步进） | O | O | O | O | — | 18 |
| VF | VRF FILTER | Set `VF P1 P2 P3 P4;`；Ans `VF P1 P2 P5P5P5 P6;` P5 000-255，P6 0 VRF/1 TUNE | O | O | O | O | **P1** | 19 |
| VG | VOX GAIN | `VG P1P1P1;` 000-255 | O | O | O | O | — | 19 |
| VM | （原文写 "VFO-A TO MEMORY CHANNEL"） | `VM;` | O | X | X | X | — | 19 |
| VS | VFO SELECT | `VS P1;` 0 VFO-A / 1 VFO-B | O | O | O | O | — | 19 |
| VX | VOX STATUS | `VX P1;` 0/1 | O | O | O | O | — | 19 |
| XT | TX CLAR | `XT P1;` 0/1 | O | O | O | O | — | 19 |

\* `RM` 在 p.3 总表标 `SET=X`，但 p.17 的帧图却给出完整的 Set 行（P1 选表头、含 P2 返回值），文档自相矛盾。

**文档自身的印刷/编号错误（实现时要小心）**
- `MX`、`NA` 的 Read/Answer 行被印成 `NX`、`MA`（p.13）。
- `AN` 的 Set 用 P2，Answer 用 P3/P4（p.4）。
- `VM` 与 `MA` 功能说明重复写成 "VFO-A TO MEMORY CHANNEL"（p.12 / p.19），而 `VM` 实际对应面板 [V/M] 键（p.3 写作 "[V/M] KEY FUNCTION"）。
- `OI` 帧图（p.15）漏印一个 `P2` 和 `P5`（详见 §5.2）。
- `PS` 印成 "POWER SWITH"；p.2 "There is three for the FT DX 9000 Command"。

---

## 4. 命令总表的 SET/READ/ANS/AI 一览（p.3 原文重建）

按 p.3 版面逐行还原（`O`/`X` 顺序 = SET, READ, ANS., AI）：

```
AB OXXX   AC OOOO   AG OOOO   AI OOOX   AL OOOO   AM OXXX   AN OOOO   BA OXXX
BC OOOO   BD OXXX   BI OOOO   BP OOOO   BS OXXX   BU OXXX   BY XOOO   CA OOOO
CH OXXX   CM OOOO   CN OOOO   CO OOOO   CS OOOO   CT OOOO   DA OOOX   DN OXXX
DP OOOO   DS OOOO   ED OXXX   EK OXXX   EU OXXX   EX OOOO   FA OOOO   FB OOOO
FK OXXX   FR OOOO   FS OOOO   FT OOOO   GT OOOO   ID XOOX   IF XOOO   IS OOOO
KC OOOO   KM OOOX   KP OOOO   KR OOOO   KS OOOO   KY OXXX   LK OOOO   LM OOOX
MA OXXX   MC OOOX   MD OOOO   MG OOOO   MK OXXX   ML OOOO   MR XOOX   MS OOOO
MW OXXX   MX OOOO   NA OOOO   NB OOOO   NL OOOO   NR OOOO   OI XOOX   OS OOOO
PA OOOO   PB OOOX   PC OOOO   PL OOOO   PR OOOO   PS OOOX   QI OXXX   QR OXXX
QS OXXX   RA OOOO   RC OXXX   RD OXXX   RF OOOO   RG OOOO   RI XOOO   RL OOOO
RM XOOO   RO OOOX   RS XOOO   RT OOOO   RU OXXX   SC OOOO   SD OOOO   SF OOOO
SH OOOO   SM XOOO   SQ OOOO   SV OXXX   TS OOOO   TX OOOO   UL XOOO   UP OXXX
VD OOOO   VF OOOO   VG OOOO   VM OXXX   VS OOOO   VX OOOO   XT OOOO
```

> 注意：`OI`、`IF`、`MR`、`RI`、`RS`、`SM`、`RM`、`UL`、`BY`、`ID` 为**只读**（SET=X）；`MW` 为**只写**（READ=X）；`AI` 本身 `AI=X`（AI 命令不会因 AI 打开而自动上报）。

---

## 5. IF / OI 应答帧逐字段

### 5.1 `IF`（VFO-A 状态）—— 共 **27 字节**（p.11 帧图，逐格核对）

| 字节# | 内容 | 宽度 | 取值 |
|---|---|---|---|
| 1–2 | `I` `F` | 2 | opcode |
| 3–5 | P1 当前存储信道号 | 3 | `000`–`117` |
| 6–13 | P2 VFO-A 频率 | **8** | Hz，ASCII 定长（如 14.250000 MHz → `01425000`） |
| 14 | P3 Clarifier 方向 | 1 | `+` 上偏 / `-` 下偏 |
| 15–18 | P3 Clarifier 偏移量 | 4 | `0000`–`9999` Hz |
| 19 | P4 RX CLAR | 1 | `0` OFF / `1` ON |
| 20 | P5 TX CLAR | 1 | `0` OFF / `1` ON |
| 21 | P6 MODE | 1 | `1` LSB, `2` USB, `3` CW, `4` FM, `5` AM, `6` FSK(RTTY-LSB), `7` CW-R, `8` PKT-L, `9` FSK-R(RTTY-USB), `A` PKT-FM, `B` FM-N, `C` PKT-U |
| 22 | P7 VFO/Memory | 1 | `0` VFO, `1` Memory, `2` Memory Tune, `3` Quick Memory Bank (QMB), `4` QMB-MT |
| 23 | P8 CTCSS | 1 | `0` OFF, `1` ENC/DEC, `2` ENC |
| 24–25 | P9 Tone Number | 2 | 见 CTCSS Tone Chart（p.6，00=67.0 Hz … 49=254.1 Hz） |
| 26 | P10 Repeater Shift | 1 | `0` Simplex, `1` Plus Shift, `2` Minus Shift |
| 27 | `;` | 1 | 终止符 |

原文参数定义（p.11）：
> "P1 000-117 (Memory Channel)　P2 VFO-A Frequency (Hz)　P3 Clarifier Direction +: Plus Shift, --: Minus Shift　Clarifier Offset: 0000 - 9999 (Hz)　P4 0: RX CLAR "OFF" 1: RX CLAR "ON"　P5 0: TX CLAR "OFF" 1: TX CLAR "ON"　P6 MODE …　P7 0: VFO 1: Memory 2: Memory Tune 3: Quick Memory Bank (QMB) 4: QMB-MT　P8 0: CTCSS "OFF" 1: CTCSS ENC/DEC 2: CTCSS ENC　P9: Tone Number　P10 0: Simplex 1: Plus Shift 2: Minus Shift"

**注意 IF 没有 RSSI/S-meter 字段**（本机 S 表用独立命令 `SM`），也没有 TX 状态字段（用 `TX` 命令）。`IF` 帧**不含 Sub 接收机信息**（Sub 用 `OI`）。

### 5.2 `OI`（OPPOSITE BAND INFORMATION，VFO-B）—— p.15

参数定义与 IF 完全同构，只是 P2 换成 VFO-B 频率：
> "P1 Current Memory Channel　P2 **VFO-B** Frequency (Hz)　P3 Clarifier Direction …　P4/P5 RX/TX CLAR　P6 MODE　P7 0: VFO 1: Memory　P8 CTCSS …　P9 Tone Number　P10 0: Simplex 1: Plus Shift 2: Minus Shift"

**但 p.15 的字节方格图漏印**：第 1 行只印到 9 号格（只有 4 个 `P2`），第 2 行只有 9 格，且**整行缺 `P5`(TX CLAR)**，第 3 行为 `P6 P7 P8 P9 P9 P10 ;`。按参数定义补齐应为与 IF 相同的 27 字节（P2 8 位、P3 5 位、P4/P5 各 1 位）。→ **OI = 27 字节，以 IF 的布局为准**（此处为原书印刷缺陷，已用坐标/渲图双重核对）。

另注：2005 版把 OI 称作 "Sub Band (VFO-B) Status"，P7 只有 `0: VFO 1: Memory`（无 QMB）。

### 5.3 `MR` / `MW`（存储信道）—— p.13，同为 27 字节

`MR` = `MR P1P1P1;` → 返回与 IF 同构的 27 字节，但 P1 为查询的信道号，P7 为 `0: VFO 1: Memory`。
`MW` = `MW P1P1P1 P2×8 …;` 写入同构 27 字节；其中 `P7 0: (Fixed)`。

---

## 6. 波特率与"8N2"的原文出处（关键：**没有 8N2**）

- 波特率出处只有两处，均未涉及数据位/停止位/校验：
  - 【OM p.148】"034. CAT RATE — Function: Sets the transceiver's computer-interface circuitry for the CAT baud rate to be used. Available Values: 4800/9600/19200/38400 bps. Default Setting: 4800 bps"
  - 【CAT书 p.7】Table 1 / menu 033："0: 4800 bps 1: 9600 bps 2: 19200 bps 3: 38400 bps"
- **"8N2" / 8 data bits / 2 stop bits / no parity 在 EH010H121、EH010H120（2005）与 OM（168 页）全文均未出现**（已用 grep 逐一确认：`8N2|parity|stop bit|data bit` 零命中）。→ **8N2 属"未找到/待确认"**，不可从本批官方文档断言。

---

## 7. AI（Auto Information）与 OI 等特殊信息命令

### 7.1 AI

- 命令定义（p.4）：
  > "AI AUTO INFORMATION — Set: `AI P1;`　P1 0: Auto Information "OFF" / 1: Auto Information "ON"　Read: `AI;`　Answer: `AI P1;`"
  > "**This parameter is set to "0" (OFF) automatically when the transceiver is turned "OFF."**"
- **机制原文只有一句**：AI 打开后，电台在状态变化时**主动向主机发送**相应帧；哪些命令支持由 p.3 总表最右列 `AI` 列标注（`O` = 支持自动上报，`X` = 不支持）。文档**没有**给出 AI 上报的具体报文样例，也**没有**说明上报间隔/去抖。
- 已知支持 AI 的命令（p.3 `AI=O`，共约 80 条）：AC AG AL BC BI BP CA CM CN CO CS CT DN DP DS EX FA FB FR FS FT GT IF IS KC KP KR KS LK ML MR MS MX NA NB NL NR OS PA PC PL PR RA RF RG RI RL RM RO RS RT SC SD SF SH SM SQ TS TX VD VF VG VS VX XT 等。
- `AI=X`（**不**会因 AI 打开而自动上报）的共 36 条：`AB AI AM BA BD BS BU CH DA DN ED EK EU FK ID KM KY LM MA MC MK MR MW OI PB PS QI QR QS RC RD RO RU SV VM UP`。其余命令 `AI=O`（以 §4 一览为准）。
- `AN` 的 AI 为 `O`（会随天线切换自动上报）。
- **断电即清零**：AI 状态不保存（p.4 原文如上）。
- 影响与风险（由原文推得）：AI 打开后应答与主动上报混在同一串口上，主机必须能容忍**非请求帧**；文档未给出区分手段（如无帧头/无序号）→ 主机只能按 opcode 分派。

### 7.2 OI 等"信息类"只读命令

- `OI`（p.15）：读 VFO-B 完整状态（27 B），`SET=X`、`AI=X`。2005 版叫 "Sub Band (VFO-B) Status"。
- `IF`（p.11）：读 VFO-A 完整状态（27 B）。
- `ID`（p.10）：`ID;` → `ID0101;`（D）/ `0102`（Contest）/ `0103`（MP）——**系列型号识别**。
- `RS`（p.17）：`RS;` → `RS P1;`（0 NORMAL / 1 MENU / 2 MENU DATA READ from CF Card）。
- `RI`（p.16）：`RI P1;` → P2（Hi-SWR / MIC-EQ / CLASS-A / REC / PLAY / DUAL 状态）。
- `BY`（p.5）忙闲、`UL`（p.18）PLL 锁相、`SM`（p.18）S 表、`RM`（p.17）14 种表头读数。

---

## 8. 文档明确写的限制与坑

1. **参数位宽/格式必须精确**（p.2 的 4 个反例，见 §2.1）。少一位、多一位、多一个符号、中间插字符都会失效。
2. **`+`/`-` 是参数字节**：`IS0+1000` 共 8 字节 + `;`；`IS` 帧总长 10 字节（p.11）。
3. **`;` 出现的位置随命令而变**（p.2 原文："The digit where this special character must appear differs depending on the command used."），不能按固定长度切帧，必须扫 `;`。
4. **命令间最小延时：未找到**。两份 CAT 文档与 OM 均未规定命令间隔、也未规定读后等待时间。唯一相关的是 menu 035 `CAT TIME OUT TIMER`（默认 **10 msec**，到时就"shut off the CAT data input"，OM p.148）。→ 实务上应在主机侧自行节流（文档无依据，属工程建议）。
5. **不需要也不存在"切到 CAT 模式"**（未找到）；但 **menu 036 CAT RTS 默认 ENABLE**，若主机不接 RTS/CTS 且菜单仍为 ENABLE，按引脚定义（p.1）RTS 输入被拉低会禁止电台发送 → 建议三线制时把 036 设为 DISABLE 或短接 RTS/CTS。
6. **只支持 4800–38400 bps 四档**，无 57600/115200（OM p.148）。38400 下 27 字节 IF 帧约 7 ms。
7. **AI 断电自动清零**（p.4），不能依赖上次会话状态。
8. **AI 打开后会出现非请求应答**（p.3 `AI` 列），主机需容错。
9. **不支持的命令**：本书没有通配/未知命令的应答说明；也未定义错误码/NAK。→ 未找到任何错误应答机制（发送非法命令的行为文档未描述）。
10. **RM 命令的矛盾**（p.3 SET=X vs p.17 有 Set 行）、**OI 帧图漏印**（p.15）、**MX/NA 的 NX/MA 错印**（p.13）——按文档直接实现会踩坑。
11. **文档没有广播/组播地址概念**：一条 RS-232C 链路只接一台电台，无地址字段。
12. **没有"echo off"机制**：Set 之后电台会回同样内容的 Answer 帧（p.4–p.18 各表），主机的接收缓冲要清干净，否则下一条 Read 会读到上一条的 Answer。

---

## 9. 2008 版（EH010H121）与 2005 版（EH010H120 / 061505）的差异

| 项目 | 2005（10 页，页眉 "FTDX9000 OPERATING MANUAL"） | 2008（18 页，EH010H121） |
|---|---|---|
| 命令数量 | 约 50 条 | 约 110 条（新增 AB/BA/AM/MA/SV/MX/QS/QI/QR/EX/KM/KC/KP/KS/KR/KY/FK/ED/EU/EK/DP/DS/LM/PB/RO/SF/SH/VD/VF/VM/VS/VX/CW…） |
| 命令总表列 | 仅 `SET / READ / ANS.` 三列 | 增加 **`AI`** 列（p.3） |
| AI 命令 | **无**（全文无 "Auto Information"） | 有（p.4） |
| IF 的 MODE | 含 `D: AM-N`（12 种） | 去掉 `D`，只到 `C`（p.11） |
| IF 的 P7 | `0: VFO 1: Memory` | `0: VFO 1: Memory 2: Memory Tune 3: QMB 4: QMB-MT`（p.11） |
| IF 参数编号 | 分开成 P3(符号)/P4(4 位偏移)/P5/P6/P7…P11 | 合并为 P3(5 位，含符号)/P4/P5/P6…P10 |
| 版本号 | p.10 版权页 `EH010H120`，`0506i-BY` | p.20 版权页 `EH010H121`，`Copyright 2008` |

两者**帧结构（2 字母 + 定长参数 + `;`）、IF 总长 27 字节、FA 8 位频率**完全一致，可视为同一协议的两代文本。

---

## 10. 与 FT-1000MP / FT-817 等旧机型协议的关系

- 在 EH010H121、EH010H120 与 FTDX9000D OM 三份文档中检索 `FT-1000`、`FT817`、`FT-897`、`Kenwood`、`compatib`：**零命中**。→ **文档未提及任何与 FT-1000MP / FT-817 的兼容性或血缘关系（未找到）**。
- 仅能陈述文档自身可证的事实：本协议是"2 字母 ASCII opcode + 定长 ASCII 参数 + `;`"的问答式结构（p.2），与 Kenwood/Yaesu 传统的 ASCII CAT 家族同构；但**"是否与 FT-1000MP 报文兼容"属未确认**，需另取 FT-1000MP 的 CAT 文档比对后才能下结论。

---

## 11. 待确认清单（文档未写 / 无法从本批文档确认）

1. 数据位、停止位、校验位（"8N2"）——**三份文档均无**。
2. 是否光电隔离、RS-232C 电平具体指标——**无**。
3. DB-9 的公/母——**无**（只写 "9-pin serial DB-9 jack"）。
4. 命令间最小延时、读后应答时限——**无**。
5. 错误应答 / NAK / 超时重发机制——**无**。
6. AI 上报的具体报文样例与间隔——**无**。
7. XON/XOFF——**无**。
8. VFO-B 的 `OI` 帧精确字节图（原书漏印，按 IF 推定 27 B）。
