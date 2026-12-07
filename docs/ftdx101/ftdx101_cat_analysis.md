# YAESU FTDX101MP / FTDX101D — CAT 协议结构化分析（重点：RS-232C 串口）

> 分析对象（全部为官方 PDF，存于本目录）
>
> | 文件 | 大小 | 页数 | 文档号/版本 | PDF 标题元数据 |
> |---|---|---|---|---|
> | `FTDX101_CAT_OM_ENG_2308-L.pdf` | 919,538 B | 26 | **2308-L**（©2023） | FTDX101MP/FTDX101D CAT Operation Reference Manual |
> | `FTDX101MP_D_OM_ENG_EH068H215_2406R-US-1.pdf` | 10,845,081 B | 125 | EH068H215 / 2406R-US-1 | FTDX101MP/FTDX101D Operation Manual |
> | `USB_Driver_Installation_Manual_ENG_2205-E.pdf` | 857,535 B | 8 | 2205-E | Virtual COM Port Driver Installation Manual |
>
> 下载源：`https://yaesu.com/Files/4CB893D7-1018-01AF-FA97E9E9AD48B50C/`（FTDX101MP 与 FTDX101D 两个产品页指向**同一份** CAT 文档 2308-L）。
> 文本层：两份主文档**全部页面均含可选中文本**（pdftotext -layout 可用，CAT 书 0 页无文本层；OM 仅封面/广告页 p.1、p.32 近乎无文本）。
> **页码约定**：下文 `CAT p.N` = CAT 书**印刷页码**（= PDF 页序 N+1，封皮为 PDF 第 1 页）；`OM p.N` 同理（OM p.102 等）。
> 未在文档中出现的内容一律标注「待确认」。

---

## 0. 结论速览（先看这 8 条）

1. **没有 CAT-1 / CAT-2 / CAT-3 这个菜单**。FTDX101 用两个**独立**波特率菜单区分物理端口：`232C RATE`（RS-232C 口）与 `CAT RATE`（USB Enhanced 口）。文档中**不存在** "CAT-1/2/3" 字样（全文检索为 0 命中）。→ 见 §1.4。
2. **波特率只有 4 档：4800 / 9600 / 19200 / 38400 bps**。**没有 115200**（CAT p.10 菜单表，OM p.102 两处措辞均为 "4800 / 9600 / 19200 / 38400 bps"）。
3. **数据位/停止位/校验全文未规定**（8N2 说法在此两版官方文档中**找不到**）→ 标「待确认」。
4. 帧：**2 字母 opcode + 定长参数 + `;`**；参数宽度按命令固定，频率 **9 位十进制 Hz**（`FA`/`FB` 参数 9 位，范围 000030000–075000000）；IF/MR/MW 的 clarifier 为 **1 位方向符 + 4 位数值**。
5. **`IF`、`MR`、`MW` 应答帧都是 28 字节（含 `;`）**：27 字符数据 + 终止符。逐字段表见 §4。
6. **`AI;`（自动信息）只在 USB 连接时可用**：原文 "NOTE: The AI command is available only when PC is connected with USB cable."（CAT p.6）→ **RS-232C 下不能用 AI**，这是本项目最关键的坑。
7. **`PS`（电源开关）在 RS-232C 下不可用**："When using an RS-232C cable, the PS command (POWER SWITCH) is not available, so the transceiver cannot be turned ON with the CAT command."（CAT p.3、p.19）。
8. **选中外部天调时 RS-232C 口直接失效**："The RS-232C jack cannot be used when the external antenna tuner is selected…"（CAT p.3，OM p.101 Note）。
9. USB 侧是 **Dual CP210x → Enhanced COM（CAT）+ Standard COM（PTT/CW/数字）**；两端口可**同时**被不同软件占用（CAT p.1–2）。

---

## 1. 物理层

### 1.1 RS-232C 连接器：9-pin DB-9（后板）

OM 后板说明（OM p.17）："This 9-pin serial DB-9 jack permits external computer control of the FTDX101."
CAT 书给出**完整引脚表**（CAT p.3，表格见 PDF 页 4；引脚号为图形内的圆圈数字，已渲染核对）：

| Pin | Pin Name | I/O | Function（英文原文） |
|---|---|---|---|
| 1 | N/A | --- | --- |
| 2 | SERIAL OUT | Output | "Outputs the Serial Data from the transceiver to the computer." |
| 3 | SERIAL IN | Input | "Inputs the Serial Data from the computer to the transceiver." |
| 4 | N/A | --- | --- |
| 5 | GND | --- | "Signal Ground" |
| 6 | N/A | --- | --- |
| 7 | RTS | --- | （无说明，I/O 列也留空） |
| 8 | CTS | --- | （无说明，I/O 列也留空） |
| 9 | N/A | --- | --- |

要点：
- 只有 **TX/RX/GND** 三个信号有定义；**RTS/CTS 在文档中没有任何功能描述、I/O 方向也未标注** → 硬件流控是否真被使用 属「待确认」。
- 引脚 2 是**本机的发送端**（与 PC 的 pin2=RXD 相对），因此 **1:1 直连即可工作**。

### 1.2 电缆：**直通线，不要交叉/零调制解调器**

CAT p.3 原文：
> "You will need a serial cable for connection to the RS-232C (serial or COM port) connector on your computer. Purchase a standard serial cable (**not the so-called "null modem" type**), ensuring it has the correct gender and number of pins (some serial COM port connectors use a 9-pin rather than 25-pin configuration)."

图例标注为 `RS-232C "Straight" Cable`（CAT p.3 图）。→ **直通线（straight-through），非 null-modem**。

### 1.3 电平与驱动

CAT p.3："The FTDX101MP/FTDX101D transceiver has a **built-in level converter**, allowing direct connection from the rear-panel RS-232C jack to the serial port of your computer **without the need of any external boxes**."

### 1.4 端口选择菜单：**没有 CAT-1/2/3**，只有两组独立配置

CAT 书菜单表（CAT p.10，Table 2，P1=03 OPERATION SETTING / P2=01 GENERAL）：

| 菜单号 | 菜单名 | 取值（原文） | 默认（OM p.102） |
|---|---|---|---|
| 03-01-09 | **232C RATE** | "0: 4800 bps 1: 9600 bps 2: 19200 bps 3: 38400 bps" | 4800 bps |
| 03-01-10 | **232C TIME OUT TIMER** | "0: 10 msec 1: 100 msec 2: 1000 msec 3: 3000 msec" | 10 msec |
| 03-01-11 | **CAT RATE** | "0: 4800 bps 1: 9600 bps 2: 19200 bps 3: 38400 bps" | 4800 bps |
| 03-01-12 | **CAT TIME OUT TIMER** | "0: 10 msec 1: 100 msec 2: 1000 msec 3: 3000 msec" | 10 msec |
| 03-01-13 | **CAT RTS** | "0: DISABLE 1: ENABLE" | ON（OM 写 "Default Setting: ON"） |
| 03-01-08 | TUNER SELECT | "0: INT 1: EXT1 2: EXT2 3: EXT3" | INT |

菜单号含义见 `EX` 命令（CAT p.9）：P1 = 菜单组 01–05，P2 = 组内页 01–07，P3 = 项目 01–23。

OM p.102 对这两组的分工写得最明确：
> **232C RATE** — "Function: Sets the baud rate for a **RS-232C jack CAT input**. Available Values: 4800 / 9600 / 19200 / 38400 bps. Default Setting: 4800 bps"
> **CAT RATE** — "Function: Sets the baud rate for a **CAT command input of the USB jack**. Available Values: 4800 / 9600 / 19200 / 38400 bps. Default Setting: 4800 bps"
> **232C TIME OUT TIMER** — "Time-Out-Timer for an **RS-232C** command input."
> **CAT TIME OUT TIMER** — "Sets the Time-Out Timer countdown time for a CAT command input of the **USB jack**."

→ **结论**：串口（DB-9）与 USB-CAT 是两条**独立**通道，各自有波特率与超时定时器；**不存在** FT-991/FTDX10 那样的 "CAT-1/CAT-2/CAT-3" 端口选择项。任务假设里的 CAT-1/2/3 对 FTDX101 **不适用**。

### 1.5 USB 侧：两个虚拟 COM 口（会影响「只用串口」的方案）

CAT p.1 原文：
> "The FTDX101MP/FTDX101D transceiver has a **built-in USB to Dual UART Bridge**…"
> "Silicon Labs Dual CP210x USB to UART Bridge : **Enhanced COM Port (COM\*\*)**"
> "Silicon Labs Dual CP210x USB to UART Bridge : **Standard COM Port (COM\*\*)**"
> "The FTDX101MP/FTDX101D contains two virtual COM ports… **Enhanced COM Port: CAT Communications (Frequency and Communication Mode Settings)**；**Standard COM Port: TX Controls (PTT control, CW Keying, Digital Mode Operation)**"
> "…the above example indicates that COM5 can be used for CAT communications **and firmware updating**, while COM6 can be used for TX control…"
> （CAT p.2）"The frequency and communication mode and PTT control can be set from the software, and CW keying, digital communication, etc. can be performed **simultaneously**."

其它 USB 注意（CAT p.2）：
> "If a "!" or "X" is displayed for the port on the Device Manager, uninstall and reinstall the virtual COM driver."
> "When using the USB cable for TX control, the transceiver may switch to the transmit mode when the computer is started."
> "Always close the application on the computer before disconnecting the USB cable."

**RS-232C 与 USB-CAT 能否同时使用？**——两份文档**均未说明** → 「待确认」。文档只说 Enhanced + Standard 两个**虚拟**口可同时工作。

### 1.6 流控：`CAT RTS` 的确切语义

OM p.102 原文（菜单 03-01-13）：
> **CAT RTS** — "Function: Configures the CAT RTS port setting. Available Values: OFF / ON. Default Setting: ON.
> Description: **Monitors the computer using the RTS signal.**
> **ON: Monitors the computer status using the RTS signal.**
> **OFF: Disables the monitoring function.**"

解读（保守）：
- `ON`（默认）= 收发信机**监视 PC 的 RTS 线**作为「上位机就绪」信号；`OFF` = **完全忽略** RTS（不再监视）。
- 文档**没有**说明它是"发送前必须检测 RTS"的硬流控（RTS/CTS 双向握手），也没写超时/无 RTS 时的行为 → 精确时序语义「待确认」。工程建议：PC 侧把 RTS 常置有效（或关闭握手）最稳。
- 该菜单在文档中被放在 **GENERAL** 组，且命名只写 "CAT RTS"（未区分 232C/USB）；是否同时作用于 DB-9 的 pin7 → 「待确认」。

---

## 2. 帧格式

### 2.1 组成与终止符

CAT p.4 原文：
> "A computer control command is composed of an **alphabetical command, various parameters, and the terminator** that signals the end of the control command."
> Example: `FA 014250000 ;` → Command / Parameter / Terminator
> "A command consists of **2 alphabetical characters**."
> "You may use either **lower or upper case** characters."
> "To signal the end of a command, it is necessary to use a **semicolon (;)**. The digit where this special character must appear **differs depending on the command used**."

→ **变长帧**：opcode 固定 2 字母，参数宽度随命令而定，以 `;` 结束；**无长度字段、无校验和**。

### 2.2 三种语义（读/写/应答）

CAT p.4：
> "Set command: Set a particular condition (to the FTDX101MP/FTDX101D)"
> "Read command: Reads an answer (from the FTDX101MP/FTDX101D)"
> "Answer command: Transmits a condition (from the FTDX101MP/FTDX101D)"
>
> 例：`FA014250000;`（Set）→ `FA;`（Read）→ 回 `FA014250000;`（Answer）

即 **同一 opcode 兼作读/写**：带参数=写，`XX;`=读，回帧=应答（**回显式**：应答帧与写帧同构）。**只有 Query 类**（`IF`/`MR`/`SM`/`RM`/`OI`/`BY`/`ID`/`RI`/`RS`/`UL`）才有 "XOOO" 这种「不可 Set」的组合。

### 2.3 参数宽度纪律（易踩坑）

CAT p.4 原文与示例：
> "The parameters to be used for each command are predetermined. The **number of digits assigned to each parameter is also predetermined**."
> 正确 `IS00+1000;`（IF SHIFT）；错误示例：`IS001000;`（"Not enough parameters specified (No direction (+) given…)"）、`IS00+100;`（Not enough digits）、`IS00_+_1000;`（Unnecessary characters）、`IS00+10000;`（Too many digits）
> "Note: If a particular parameter is not applicable…, the parameter digits should be **filled using any character except the ASCII control codes (00 to 1Fh) and the terminator (;)**."

→ 参数**必须补足固定位数**，不足位可用任意可打印字符填充；**不能在参数中插入空格等额外字符**。

### 2.4 命令表 O/X 列

CAT p.5 表头为 `Command | Function | Set | Read | Ans. | AI`，单元格用 `O` / `X`。文档**未给出图例**；按上下文（如 `IF`="XOOO"、`BY`="XOOO"、`SM`="XOOX"）可判定 **O=支持 / X=不支持**。→ 「图例未明示，按上下文推断」。

---

## 3. 完整命令表（104 条，CAT p.5–24）

`S/R/A/AI` = Set / Read / Answer / AI 自动输出（取自 CAT p.5 索引表，`O`=支持）。参数为 **Set 帧参数**（`P1` = 1 位，`P1P1` = 2 位，`P1P1P1` = 3 位…）。

| Op | 功能 | 参数（Set） | S/R/A/AI | 页 |
|---|---|---|---|---|
| AB | MAIN BAND TO SUB BAND | （无参数，`AB;`） | O/X/X/X | 6 |
| AC | ANTENNA TUNER CONTROL | `P1 P2 P3`（P1,P2 固定 0；P3: 0=OFF 1=ON 2=Tuning Start/Stop） | O/O/O/O | 6 |
| AG | AF GAIN | `P1 P2P2P2`（P1 0=MAIN/1=SUB；P2 000–255） | O/O/O/O | 6 |
| AI | AUTO INFORMATION | `P1`（0=OFF 1=ON） | O/O/O/**X** | 6 |
| AM | MAIN BAND TO MEMORY CHANNEL | （无参数） | O/X/X/X | 6 |
| AN | ANTENNA NUMBER | `P1 P2`（P1 0=MAIN/1=SUB；P2 1=ANT1 2=ANT2 3=ANT3）；Ans `P1 P2 P4`(P4=0 固定) | O/O/O/O | 6 |
| AO | AMC OUTPUT LEVEL | `P1P1P1` 001–100 | O/O/O/O | 6 |
| AV | ANTI VOX LEVEL | `P1P1P1` 001–100 | O/O/O/O | 6 |
| BA | SUB BAND TO MAIN BAND | （无参数） | O/X/X/X | 7 |
| BC | AUTO NOTCH | `P1 P2`（带选择/P2 0=OFF 1=ON） | O/O/O/O | 7 |
| BD | BAND DOWN | `P1`（0=MAIN 1=SUB） | O/X/X/X | 7 |
| BI | BREAK-IN | `P1`（0=OFF 1=ON） | O/O/O/O | 7 |
| BM | SUB BAND TO MEMORY CHANNEL | （无参数） | O/X/X/X | 7 |
| BP | MANUAL NOTCH | `P1 P2 P3P3P3`（P2=0: 000=OFF/001=ON；P2=1: 001–320 = 频率×10 Hz） | O/O/O/O | 7 |
| BS | BAND SELECT | `P1P1` 00=1.8M…05=14M…0A=50M 0B=GEN 0C=MW 11=70M | O/X/X/X | 7 |
| BU | BAND UP | `P1`（0=MAIN 1=SUB） | O/X/X/X | 7 |
| BY | BUSY | 只读；Ans `P1 P2`（MAIN/SUB busy 0/1） | X/O/O/O | 8 |
| CH | CHANNEL UP/DOWN | `P1`（0=UP 1=DOWN） | O/X/X/X | 8 |
| CN | CTCSS/DCS NUMBER | `P1 P2 P3P3P3`（P2=0 CTCSS；P3 000–049 音表 Table 1） | O/O/O/O | 8 |
| CO | CONTOUR | `P1 P2 P3P3P3P3`（P2: 0=ON/OFF 1=FREQ 2=APF ON/OFF 3=APF FREQ） | O/O/O/O | 8 |
| CS | CW SPOT | `P1`（0=OFF 1=ON） | O/O/O/O | 8 |
| CT | CTCSS | `P1 P2`（P2: 0=OFF 1=ENC/DEC 2=ENC） | O/O/O/O | 8 |
| DA | DIMMER | 只读；Ans `P1P1 P2P2 P3P3 P4P4`（P3/P4 00–20） | O/O/O/X | 8 |
| DN | MIC DOWN | （无参数） | O/X/X/X | 9 |
| DT | DATE AND TIME | `P1` + 变长 `P2…`（P1=0 `yyyymmdd`；P1=1 `hhmmss` UTC） | O/O/O/X | 9 |
| ED | ENCODER DOWN | `P1 P2P2`（P1 0–8 选旋钮；P2 01–99 步数） | O/X/X/X | 9 |
| EM | ENCODE MEMORY | `P1 P2` + 最多 50 字符 ASCII | O/O/O/X | 9 |
| EN | ENCODE | `P1 P2`（0=RTTY 1=DATA；1–5ch） | O/X/X/X | 9 |
| EU | ENCODER UP | `P1 P2P2`（同 ED） | O/X/X/X | 9 |
| EX | MENU | `P1P1 P2P2 P3P3` + 变长 `P4…`（见 §6.3） | O/O/O/O | 9 |
| FA | FREQUENCY MAIN BAND | `P1×9` 000030000–075000000 Hz | O/O/O/O | 13 |
| FB | FREQUENCY SUB BAND | `P1×9`（同上） | O/O/O/O | 13 |
| FN | FINE TUNING | `P1`（0/1） | O/O/O/O | 13 |
| FR | FUNCTION RX | `P1 P2`（0=RX 1=Mute，MAIN/SUB） | O/O/O/O | 13 |
| FS | FAST STEP | `P1` 0–7（MAIN/SUB FAST 组合） | O/O/O/O | 13 |
| FT | FUNCTION TX | `P1` 0–3；Ans `P2`（0=MAIN 1=SUB 发射） | O/O/O/O | 13 |
| GT | AGC FUNCTION | `P1 P2`（P2: 0=OFF 1=FAST 2=MID 3=SLOW 4=AUTO）；Ans `P1 P3`（P3 含 AUTO-FAST/MID/SLOW） | O/O/O/O | 13 |
| ID | IDENTIFICATION | 只读；Ans `ID` + 4 位（**0681=FTDX101D，0682=FTDX101MP**） | X/O/O/X | 14 |
| IF | INFORMATION | 只读（Set 行单元格为空）；Ans 28 字节，见 §4 | X/O/O/O | 14 |
| IS | IF-SHIFT | `P1 P2 P3 P4P4P4P4`（P3 `+`/`-`；P4 0–1200 Hz/20 Hz） | O/O/O/O | 14 |
| KM | KEYER MEMORY | `P1`（1–5）+ 最多 50 字符 | O/O/O/X | 14 |
| KP | KEY PITCH | `P1P1`（00=300 Hz–75=1050 Hz，10 Hz/step） | O/O/O/O | 14 |
| KR | KEYER | `P1`（0/1） | O/O/O/O | 14 |
| KS | KEY SPEED | `P1P1P1` 004–060 WPM | O/O/O/O | 14 |
| KY | CW KEYING | `P1`（1–5 记忆键播、6–A 消息键播） | O/X/X/X | 15 |
| LK | LOCK | `P1` 0–7（MAIN/SUB 组合） | O/O/O/O | 15 |
| LM | LOAD MESSAGE | `P1 P2`（DVS 录音 0–5） | O/O/O/X | 15 |
| MA | MEMORY CHANNEL TO MAIN BAND | （无参数） | O/X/X/X | 15 |
| MB | MEMORY CHANNEL TO SUB BAND | （无参数） | O/X/X/X | 15 |
| MC | MEMORY CHANNEL | `P1P1P1`（001–099 / `P1L`–`P9U` PMS / `5xx` / `EMG`） | O/O/O/X | 15 |
| MD | OPERATING MODE | `P1 P2`（P2: 1=LSB 2=USB 3=CW-U 4=FM 5=AM 6=RTTY-L 7=CW-L 8=DATA-L 9=RTTY-U A=DATA-FM B=FM-N C=DATA-U D=AM-N E=PSK F=DATA-FM-N） | O/O/O/O | 15 |
| MG | MIC GAIN | `P1P1P1` 000–100 | O/O/O/O | 15 |
| ML | MONITOR LEVEL | `P1 P2P2P2`（P1=0 时 P2 0000=OFF/001=ON；P1=1 时 000–100） | O/O/O/O | 16 |
| MR | MEMORY READ | `P0P0P0`（通道号）；Ans 28 字节，见 §4 | X/O/O/X | 16 |
| MS | METER SW | `P1 P2`（MAIN: 0=POW 1=COMP 2=TEMP 3=SWR；SUB: 0=ALC 1=VDD 2=ID） | O/O/O/O | 16 |
| MT | MEMORY CHANNEL WRITE/TAG | 最长 50 字符帧，含 `P12`=标签最多 12 字符 ASCII | O/O/O/X | 16 |
| MW | MEMORY WRITE | 28 字节帧（同 IF 结构） | O/X/X/X | 17 |
| MX | MOX SET | `P1`（0=OFF 1=ON） | O/O/O/O | 17 |
| NA | NARROW | `P1 P2`（0=OFF 1=ON） | O/O/O/O | 17 |
| NB | NOISE BLANKER | `P1 P2`（0=OFF 1=ON） | O/O/O/O | 17 |
| NL | NOISE BLANKER LEVEL | `P1 P2P2P2`（P1=0 固定；P2 000–010） | O/O/O/O | 17 |
| NR | NOISE REDUCTION | `P1 P2`（0=OFF 1=ON） | O/O/O/O | 17 |
| OI | OPPOSITE BAND INFORMATION | 只读；Ans 28 字节（**VFO-B** 频率），见 §5.2 | X/O/O/O | 18 |
| OS | OFFSET (REPEATER SHIFT) | `P1 P2`（0=Simplex 1=Plus 2=Minus）**仅 FM** | O/O/O/O | 18 |
| PA | PRE-AMP (IPO) | `P1 P2`（0=IPO 1=AMP1 2=AMP2） | O/O/O/O | 18 |
| PB | PLAY BACK | `P1 P2`（DVS 播放 0=Stop 1–5=CH） | O/O/O/X | 18 |
| PC | POWER CONTROL | `P1P1P1` 005–100(D) / 005–200(MP) | O/O/O/O | 18 |
| PL | SPEECH PROCESSOR LEVEL | `P1P1P1` 000–100 | O/O/O/O | 18 |
| PR | SPEECH PROCESSOR | `P1 P2`（P1 0=PROC 1=Parametric EQ；P2 1=OFF 2=ON） | O/O/O/O | 18 |
| PS | POWER SWITCH | `P1`（0/1）；**需连发两次**（见 §7.3）；**RS-232C 不可用** | O/O/O/X | 19 |
| QI | QMB STORE | （无参数） | O/X/X/X | 19 |
| QR | QMB RECALL | （无参数） | O/X/X/X | 19 |
| QS | QUICK SPLIT | （无参数） | O/X/X/X | 19 |
| RA | RF ATTENUATOR | `P1 P2`（0=OFF 1=6dB 2=12dB 3=18dB） | O/O/O/O | 19 |
| RC | CLAR CLEAR | （无参数） | O/X/X/X | 19 |
| RD | CLAR DOWN | `P1P1P1P1` 0000–9990 Hz | O/X/X/X | 19 |
| RF | ROOFING FILTER | `P1 P2`（1=12k 2=3k 3=1.2k 4=600 5=300；6–A 为 option 同义）；Ans `P1 P3` | O/O/O/O | 19 |
| RG | RF GAIN | `P1 P2P2P2` 000–255 | O/O/O/O | 20 |
| RI | RADIO INFORMATION | 只读；Ans `P1 P2`（P1 0=Hi-SWR 3=REC 4=PLAY；P2 0=OFF 1=ON） | X/O/O/O | 20 |
| RL | NOISE REDUCTION LEVEL | `P1 P2P2` 01–15 | O/O/O/O | 20 |
| RM | READ METER | 只读；Ans `P1 P2P2P2 P3P3P3`（P1 0/1=S MAIN/SUB,3=COMP,4=ALC,5=PO,6=SWR,7=IDD,8=VDD,9=TEMP） | X/O/O/O | 20 |
| RS | RADIO STATUS | 只读；Ans `P1`（0=NORMAL 1=MENU MODE） | X/O/O/O | 20 |
| RT | CLAR | `P1`（0=RX CLAR OFF 1=ON） | O/O/O/O | 20 |
| RU | CLAR UP (RX CLAR +) | `P1P1P1P1` 0000–9990 Hz | O/X/X/X | 20 |
| SC | SCAN | `P1`（0=OFF 1=ON/UP 2=ON/DOWN） | O/O/O/O | 20 |
| SD | SEMI BREAK-IN DELAY TIME | `P1P1`（00=30ms 01=50 02=100 … 33=3000 ms） | O/O/O/O | 21 |
| SF | SUB DIAL | `P1 P2`（P1 0=MPVD 1=MULTI；P2 功能码） | O/O/O/O | 21 |
| SH | WIDTH | `P1 P2 P3P3`（P2 固定 0；P3 00–21，Table 3） | O/O/O/O | 21 |
| SM | S METER | 只读；Ans `P1 P2P2P2` 000–255 | X/O/O/X | 21 |
| SQ | SQUELCH LEVEL | `P1 P2P2P2` 000–100 | O/O/O/O | 21 |
| SS | SPECTRUM SCOPE | `P1 P2 P3 P4 P5 P6 P7`（P2 0–8 子项，见 §6.6） | O/O/O/O | 22 |
| ST | SPLIT | `P1`（0=OFF 1=ON 2=ON+5 kHz Up） | O/O/O/O | 22 |
| SV | SWAP VFO | （无参数） | O/X/X/X | 22 |
| SY | SYNC | `P1`（0=OFF 1=ON 2=ON+Copy） | O/O/O/O | 22 |
| TX | TX SET | `P1`（0=RADIO TX OFF/CAT TX OFF 1=RADIO OFF/CAT ON 2=RADIO ON/CAT OFF） | O/O/O/O | 22 |
| UL | PLL UNLOCK STATUS | 只读；Ans `P1`（0=Lock 1=Unlock） | X/O/O/O | 23 |
| UP | MIC UP | （无参数） | O/X/X/X | 23 |
| VD | VOX DELAY / DATA VOX DELAY | `P1P1P1P1`（00=30ms…33=3000 ms） | O/O/O/O | 23 |
| VG | VOX GAIN | `P1P1P1` 000–100 | O/O/O/O | 23 |
| VM | [V/M] KEY FUNCTION（MAIN→MEM CH） | （无参数） | O/X/X/X | 23 |
| VS | VFO SELECT | `P1`（0=MAIN 1=SUB） | O/O/O/O | 23 |
| VT | VCT (VC TUNE) | `P1 P2 P3 P4`；Ans `P1 P2 P5P5P5 P6` | O/O/O/O | 23 |
| VX | VOX | `P1`（0=OFF 1=ON） | O/O/O/O | 23 |
| XT | TX CLAR | `P1`（0=OFF 1=ON） | O/O/O/O | 24 |
| ZI | ZERO IN | `P1`（0=MAIN 1=SUB） | O/X/X/X | 24 |

补充（来自 CAT p.5 索引表的同名条目，正文以 Detail 页为准）：`AN` 答案帧为 `AN P1 P2 P4`；`BY` 为纯查询；`DA`、`IF`、`MR`、`RM`、`SM`、`BY`、`ID`、`RI`、`RS`、`UL` 均无 Set。

---

## 4. `IF` 应答帧逐字段布局（28 字节，CAT p.14）

CAT p.14 原文（Answer 行）：`I F P1 P1 P1 P2 P2 P2 P2 P2` / `P2 P2 P2 P2 P3 P3 P3 P3 P3 P4` / `P5 P6 P7 P8 P9 P9 P10 ;`（列标 1…30，实际用到 1–28）

| 字节# | 字段 | 宽度 | 含义（原文） | 取值 |
|---|---|---|---|---|
| 1–2 | `IF` | 2 | 命令字 | 固定 `IF` |
| 3–5 | P1 | 3 | Memory Channel | "001-099 (Memory Channel), P1L-P9U (PMS), 5xx (5MHz BAND), EMG (EMERGENCY CH)" |
| 6–14 | P2 | **9** | "VFO-A Frequency (Hz)" | 十进制 Hz，9 位 |
| 15 | P3 | 1 | "Clarifier Direction +: Plus Shift, --: Minus Shift" | `+` / `-` |
| 16–19 | P3 | 4 | "Clarifier Offset: 0000 - 9990 (Hz)" | 4 位数值 |
| 20 | P4 | 1 | "RX CLAR "OFF"/"ON"" | 0/1 |
| 21 | P5 | 1 | "TX CLAR "OFF"/"ON"" | 0/1 |
| 22 | P6 | 1 | MODE: "1: LSB 2: USB 3: CW-U 4: FM 5: AM 6: RTTY-L 7: CW-L 8: DATA-L 9: RTTY-U A: DATA-FM B: FM-N C: DATA-U D: AM-N E: PSK F: DATA-FM-N" | 1 hex 字符 |
| 23 | P7 | 1 | "0: VFO 1: Memory 2: Memory Tune 3: Quick Memory Bank (QMB) 4: - 5: PMS" | 1 字符 |
| 24 | P8 | 1 | "0: OFF 1: CTCSS ENC/DEC 2: CTCSS ENC" | 0–2 |
| 25–26 | P9 | 2 | "P9 00: (Fixed)" | 固定 `00` |
| 27 | P10 | 1 | "0: Simplex 1: Plus Shift 2: Minus Shift" | 0–2 |
| 28 | `;` | 1 | 终止符 | `;` |

**合计 27 字符 + `;` = 28 字节**。示例：`IF001014250000+0000000000000022000;`（示意，仅示宽度；实际须按上表逐字段拼接）。
> 注：字段宽度**不是**在正文中以"数字网格"直接写出 9 位，而是由 CAT p.14 的列号（1–30）逐格标注推得；已用 300 dpi 渲染核对列对齐（`docs/ftdx101/img_cat_p15_if.png`）。MR/MW 使用完全相同的 28 字节结构（仅命令字不同）。

---

## 5. 其它查询帧

### 5.1 `MR`（MEMORY READ，CAT p.16）
`MR P0P0P0 ;`（读指定通道）→ 应答：`MR` + P1(3) + P2(9,Hz) + P3(1+4,clarifier) + P4 + P5 + P6(mode) + P7(VFO/Memory) + P8(CTCSS) + P9(2,=`00`) + P10(shift) + `;` = **28 字节**。

### 5.2 `OI`（OPPOSITE BAND INFORMATION，CAT p.18）
`OI ;` → 应答与 IF 同构，但 P2 为 **"VFO-B Frequency (Hz)"**（即另一信道/波段的频率信息）。**这是双信道机读取"另一边"频率的唯一命令**（IF 只给 VFO-A）。
> 文档在 OI 的 P6 说明里印作 "D: AM-N E: PSK E: DATA-FM-N"（与 IF 的 "F: DATA-FM-N" 有 1 字符出入，疑为文档笔误）→ 以 IF/MD 的 `F` 为准，此点标「待确认」。

### 5.3 `MW`（MEMORY WRITE，CAT p.17）
Set 帧即 28 字节：`MW` + P1(3) + P2(9) + P3(5) + P4 + P5 + P6 + P7(固定0) + P8 + P9(2) + P10 + `;`。Read = `MW;`（文档 Read 行仅列列号，未给独立参数）。

### 5.4 `MT`（MEMORY CHANNEL WRITE/TAG，CAT p.16）
最长 50 字符 + `;`：`MT` + 通道(3) + 频率(9) + clarifier(5) + P4 + P5 + P6 + P7(Set 固定 0 / Read 0=VFO 1=Memory) + P8 + P9(2) + P10 + P11(固定0) + **P12×12 = TAG 字符（最多 12 个 ASCII）**。
写入通道号：`MT P0P0P0 ;`（如 `MT005;`）。

### 5.5 `MC`（MEMORY CHANNEL 选择，CAT p.15）
`MC P1P1P1 ;` 例如 `MC005;`；也可 `MCP1L`–`MCP9U`（PMS）、`MC5xx`（5 MHz 波段）、`MCEMG`。

---

## 6. 自动信息与菜单/扫描/频谱

### 6.1 `AI`（AUTO INFORMATION，CAT p.6）
```
Set    AI P1 ;      P1: 0=Auto Information "OFF"  1="ON"
Read   AI ;
Answer AI P1 ;
```
原文两条 NOTE：
> "**NOTE: The AI command is available only when PC is connected with USB cable.**"
> "This parameter is set to "0" (OFF) automatically when the transceiver is turned "OFF"."

→ 对本项目（RS-232C）意义：**AI 不可用**；必须用**轮询**（`FA;`/`FB;`/`IF;`…）方式。
→ 文档**未**描述 AI ON 时**具体推送哪些帧/间隔**（索引表 AI 列的 `O` 只是"该命令是否受 AI 影响"）→ 「待确认」。若在 USB 下使用，AI ON 时的自动帧与主动查询会产生**应答混淆**，文档未告诫 → 「待确认」。

### 6.2 `EX`（MENU，CAT p.9 + Table 2 p.10–13）
```
Set    EX P1 P1 P2 P2 P3 P3 P4 ~ P4 ;
Read   EX P1 P1 P2 P2 P3 P3 ;
Answer EX P1 P1 P2 P2 P3 P3 P4 ~ P4 ;
```
- **菜单号是 6 位（2+2+2）**，不是 3 位：`P1`=01–05（组）、`P2`=01–07（页）、`P3`=01–23（项）。
- `P4` 为**变长**参数，位数由具体菜单项决定（Table 2 最后一列给出 Digits：1/2/3/4 位）。
- 例：读 `232C RATE`（P1=03, P2=01, P3=09）→ 发 `EX030109;`；按 Table 2 该参数 1 位，应答应为 `EX0301090;`（0=4800 bps）。**此拼接为按表推演，文档未给该条示例，实测请以读回为准。**
- 组：01=RADIO SETTING，02=CW SETTING，03=OPERATION SETTING，04=DISPLAY SETTING（Table 2 标注）。
- 常用项（含本项目相关）：
  - `03-01-08 TUNER SELECT`：0=INT 1=EXT1 2=EXT2 3=EXT3（非 INT 时 **RS-232C 失效**）
  - `03-01-09 232C RATE`：0/1/2/3 = 4800/9600/19200/38400
  - `03-01-10 232C TIME OUT TIMER`：0/1/2/3 = 10/100/1000/3000 msec
  - `03-01-11 CAT RATE`、`03-01-12 CAT TIME OUT TIMER`（USB 侧）
  - `03-01-13 CAT RTS`：0=DISABLE 1=ENABLE
  - `03-01-14 QMB CH`、`03-01-15 MEM GROUP`、`03-01-18 TX TIME OUT TIMER`

### 6.3 `SC`（SCAN，CAT p.20）
`SC P1 ;` → 0=Scan OFF，1=Scan ON (UP ward)，2=Scan ON (DOWN ward)。可读可写。

### 6.4 `SH`（WIDTH，CAT p.21）
`SH P1 P2 P3P3 ;` → P1 0=MAIN/1=SUB，P2 固定 `0`，P3 `00`–`21` 查 Table 3（SSB 300–3200 Hz；CW 50–3000 Hz；RTTY 50–3000 Hz；PSK 50–3000 Hz）。**默认带宽随 roofing filter 变化**（Table 3 脚注）。

### 6.5 `SM`（S METER，CAT p.21）
只读：`SM P1 ;`（P1 0=MAIN 1=SUB）→ `SM P1 P2P2P2 ;`，P2 = 000–255。索引表标 AI=`O`（AI ON 时会自动推送）。

### 6.6 `SS`（SPECTRUM SCOPE，CAT p.22）与 `BI`（BREAK-IN）
`BI` 是 CW 半插入（`BI P1;` 0/1），**不是**频谱"BI"。频谱相关命令只有 `SS`：
```
Set/Read: SS P1 P2 P3 P4 P5 P6 P7 ;     Answer: SS P1 P2 P3 P4 P5 P6 P7 ;
P1 0=MAIN 1=SUB
P2 0=SPEED 1=PEAK 2=MARKER 3=COLOR 4=LEVEL 5=SPAN 6=MODE 7=AF-FFT/OSCILLOSCOPE 8=HOLD
P2=0 SPEED:   P3 0=SLOW1 1=SLOW2 2=FAST1 3=FAST2 4=FAST3
P2=1 PEAK:    P3 0=LV1 … 4=LV5
P2=2 MARKER:  P3 0=OFF 1=ON
P2=3 COLOR:   P3 0=COLOR-1 … A=COLOR-11(DIRECT SAMPLING); P4 0=COLOR-12 … 6=COLOR-18(NARROW BAND); P5 0=NARROW BAND COLOR OFF 1=ON
P2=4 LEVEL:   P3–P7 -30.0 ~ +30.0 dB（0.5 dB step）
P2=5 SPAN:    P3 0=1k 1=2k 2=5k 3=10k 4=20k 5=50k 6=100k 7=200k 8=500k 9=1M (Hz)
P2=6 MODE:    P3 0=3DSS CENTER 1=3DSS CURSOR 2=3DSS FIX 3=W/F CENTER(L) … B=W/F FIX(S)
P2=7 AF-FFT/OSC: P3 0/1/2 = AF-FFT ATT 0/10/20 dB；P4 = OSC Level ATT；P5 = OSC Time(1/3/10/30/100/300 ms)
P2=8 HOLD:    P3 0=OFF 1=ON
```
**没有 `SS` 之外的示波器取点命令**（如 Yaesu 其它机型的 `BI` 频谱数据块 / `SS` 二进制块）在此文档中**不存在** → 待确认（若需频谱数据需另找资料）。**频谱扫描数据块的读取方式在本 CAT 书中未提供**。

---

## 7. 文档明确写出的限制与坑

### 7.1 RS-232C 专属限制
1. **PS 命令不可用**（CAT p.3 顶栏 + p.19 重复）：
   > "When using an RS-232C cable, the "PS" command (POWER SWITCH) is not available, so the transceiver cannot be turned ON with the CAT command."
   → **无法用串口开机**（这是"远程开机"类需求的硬限制；需 USB 或外部硬件如 FH-2/网络）。
2. **外接天调优先占用**（CAT p.3；OM p.101）：
   > "The RS-232C jack cannot be used when the external antenna tuner is selected on the menu mode "OPERATION SETTING" → "GENERAL" → "TUNER SELECT"."
   > "NOTE: The RS-232C jack cannot be used while using the external antenna tuner."
3. **AI 不可用**（CAT p.6，见 §6.1）。
4. **必须直通线**，非 null-modem（CAT p.3，见 §1.2）。
5. **两套独立的速率/超时配置**（`232C RATE` vs `CAT RATE`），改错菜单是最常见的"串口无响应"原因（OM p.102）。

### 7.2 超时（TOT）语义
- `232C TIME OUT TIMER`（10/100/1000/3000 ms，默认 **10 ms**，CAT p.10 / OM p.102）的用词是"Time-Out-Timer for an RS-232C command input"；OM p.102 的描述为"Sets the Time-Out-Timer **countdown time** for an RS-232C command input."
  → 即**命令内字符间/帧内的接收超时**（长时间无后续字符则丢弃该帧）。**具体是"整帧超时"还是"字符间超时"，文档未明说** → 「待确认」。
- `CAT TIME OUT TIMER`：同上，但作用于 USB 侧 CAT 输入。
- **`TX TIME OUT TIMER`（0–30 min）是发射超时，与 CAT 传输无关**，勿混淆（CAT p.10 / OM p.103）。

### 7.3 `PS` 的两次发送时序（USB 下）
CAT p.19：
> "This command requires dummy data be initially sent. Then after one second and before two seconds the command is sent. (For example, Send "PS1;" command, wait 1 second, and then Send "PS1;" command again within 2 seconds.)"

### 7.4 其它已知坑
- **`ID` 机型码**：`0681`=FTDX101D，`0682`=FTDX101MP（CAT p.14）——探测/兼容判定用。
- **`IF` 只有 VFO-A**；SUB/VFO-B 必须用 `FB;`（频率）+ `OI;`（整帧）。
- **`EX` 读回**可确认 `TUNER SELECT`、`232C RATE` 等关键设置（推荐启动自检）。
- **`VS` 决定 MAIN/SUB 主操作信道**；许多"MAIN/SUB 选择型"命令（带 `P1` 0/1 的）不受 `VS` 影响，需逐命令给 `P1`。
- **`MD` 的模式码含 `E: PSK`、`F: DATA-FM-N`**，且 `B: FM-N` 与 `C: DATA-U` 顺序易记错（CAT p.15）。
- 参数不足/超长/插空格 → 命令被忽略（CAT p.4 示例），**无错误应答机制**（文档未定义 NAK/错误帧）→ 只能靠读回校验。
- **文件层面**：CAT 书**没有** RS-232C 的 8N2/校验说明，也没有"RS-232C 与 USB 能否同时使用"的说明。

---

## 8. 待确认清单（文档中查不到）

| # | 事项 | 状态 |
|---|---|---|
| 1 | 数据位/停止位/校验（业界常说 8N2） | 两份官方 PDF 均未提及；**只在文档外经验值**，需实测 |
| 2 | pin7 RTS / pin8 CTS 的功能与方向（I/O 列为空） | 未定义 |
| 3 | `CAT RTS` 是否作用于 DB-9 的 RTS（菜单名未区分端口） | 未说明 |
| 4 | `232C TIME OUT TIMER` 是整帧超时还是字符间超时 | 未说明 |
| 5 | RS-232C 与 USB-CAT 可否**同时**使用 | 未说明 |
| 6 | AI ON 时自动帧的清单/触发条件/周期 | 未说明 |
| 7 | 频谱（SCOPE）波形数据如何读取 | 本 CAT 书未提供 |
| 8 | 是否存在 115200 bps（更高固件） | 本文档（2308-L）仅 4 档，无 115200 |
| 9 | OI 帧 P6 的 "E: DATA-FM-N" 是否为 "F" 之笔误 | 与 IF/MD 冲突，疑笔误 |

---

## 9. 复现命令

```bash
cd docs/ftdx101
pdftotext -layout FTDX101_CAT_OM_ENG_2308-L.pdf FTDX101_CAT_OM_ENG_2308-L.txt
pdftotext -layout FTDX101MP_D_OM_ENG_EH068H215_2406R-US-1.pdf FTDX101_OM_ENG.txt
# 分页标记（便于引用页码）
python3 - <<'PY'
raw=open('FTDX101_CAT_OM_ENG_2308-L.txt','rb').read().decode('utf-8','replace')
open('cat_pages.txt','w',encoding='utf-8').write("\n".join(f"\n===== [PDFPAGE {i}] =====\n"+p.rstrip() for i,p in enumerate(raw.split('\f'),1)))
PY
# 图形化引脚表/IF 帧（文本层缺引脚号与列对齐时使用）
python3 -c "import pymupdf;d=pymupdf.open('FTDX101_CAT_OM_ENG_2308-L.pdf');d[3].get_pixmap(dpi=260).save('img_cat_p4.png');d[14].get_pixmap(dpi=300).save('img_cat_p15_if.png')"
```

MD5：
- `FTDX101_CAT_OM_ENG_2308-L.pdf` = `a781aa394afe3bf07ac7cfa8a3ea4c35`
- `FTDX101MP_D_OM_ENG_EH068H215_2406R-US-1.pdf` = `a2f5ee2fbc8e788ba19c18b5adf8fefe`
- `USB_Driver_Installation_Manual_ENG_2205-E.pdf` = `cb23170fc716fd12f92673af49ddae5c`
