# FTDX-9000 vs FTDX-101MP/D：第三方开源实现中的 RS-232C CAT 差异

> 结论全部来自**可编译的第三方源码**（Hamlib 主来源 + flrig 第二来源），每条结论后附 `文件:行号`。
> 找不到的一律写"未找到"。源码归档见同目录 `src/`，版本信息见 `SOURCES.txt`。
>
> 引用缩写：
> - `HL/` = Hamlib `1b3fb4a`（`rigs/yaesu/…`）
> - `FL/` = flrig `915d98c`（`src/rigs/yaesu/…`、`src/include/yaesu/…`）

---

## 0. 先纠正三个前提

| 常见假设 | 源码实际 |
|---|---|
| Hamlib 有 `rigs/yaesu/ftdx9000.c` | **未找到**。FTDX-9000 由 `HL/ft9000.c` 实现，`model_name = "FTDX-9000"`（`HL/ft9000.c:46`）；另有 `ft9000Old_caps`（`"FTDX-9000 Old"`，`HL/ft9000.c:228-231`）。`ft9000.c` 通过 include `"newcat.h"`（`HL/ft9000.c:33`）复用 newcat 引擎。 |
| FTDX-101 走"独立协议栈" | 也走 newcat。`ftdx101.c` / `ftdx101mp.c` 只是 caps + 少量宽度/滤波器表，**所有 API 都指向 `newcat_*`**（`HL/ftdx101.c:337-396`、`HL/ftdx101mp.c:76-283`）。两代机型的全部差异都集中在 `newcat.c` 的 `is_ftdx9000 / is_ftdx101d / is_ftdx101mp` 分支里。 |
| "每条命令 5 字节 + `;`" | **不成立**。两台机都是 ASCII 变长帧：`<2 字母命令><参数域>;`。例：`FA;` 3 字节、`MC003;` 6 字节、`MW…` 28 字节（9 位频率）/ 27 字节（8 位频率）。真正的"5 字节定长二进制帧"是旧世代 FT-8x7/FT-990 的 opcode 协议，只在 Hamlib 的**探测器**里出现：`static const unsigned char cmd[YAESU_CMD_LENGTH] = { 0x00, 0x00, 0x00, 0x00, 0xfa};`（`HL/yaesu.c:143`），与这两台新机器的 CAT 无关。 |

---

## 1. 串口参数硬数值对照

### 1.1 Hamlib rig_caps（声明值）

| 字段 | FTDX-9000 | FTDX-9000 Old | FTDX-101D | FTDX-101MP | 出处 |
|---|---|---|---|---|---|
| `serial_rate_min` | 4800（注释 `/* Default rate per manual */`） | 4800 | 4800 | 4800 | `HL/ft9000.c:55`、`:240`；`HL/ftdx101.c:199`；`HL/ftdx101mp.c:88` |
| `serial_rate_max` | 38400 | 38400 | 38400 | 38400 | `HL/ft9000.c:56`、`:241`；`HL/ftdx101.c:200`；`HL/ftdx101mp.c:89` |
| `serial_data_bits` | 8 | 8 | 8 | 8 | `HL/ft9000.c:57`；`HL/ftdx101.c:201`；`HL/ftdx101mp.c:90` |
| `serial_stop_bits` | **2**，注释 `/* Assumed since manual makes no mention */` | 2（同注释） | 2（无注释） | 2（无注释） | `HL/ft9000.c:58`、`:243`；`HL/ftdx101.c:202`；`HL/ftdx101mp.c:91` |
| `serial_parity` | `RIG_PARITY_NONE` | 同 | 同 | 同 | `HL/ft9000.c:59`；`HL/ftdx101.c:203` |
| `serial_handshake` | `RIG_HANDSHAKE_HARDWARE` | 同 | 同 | 同 | `HL/ft9000.c:60`；`HL/ftdx101.c:204` |
| `write_delay` | `FT9000_WRITE_DELAY` = **0** | 0 | `FTDX101_WRITE_DELAY` = **0** | 0 | `HL/ft9000.h:148`；`HL/ftdx101.h:199` |
| `post_write_delay` | `FT9000_POST_WRITE_DELAY` = **5** | 5 | `FTDX101_POST_WRITE_DELAY` = **5** | 5 | `HL/ft9000.h:153`；`HL/ftdx101.h:204` |
| `timeout` | **2000** | 2000 | **2000** | 2000 | `HL/ft9000.c:63`；`HL/ftdx101.c:207`；`HL/ftdx101mp.c:96` |
| `retry` | **3** | 3 | **3** | 3 | `HL/ft9000.c:64`；`HL/ftdx101.c:208`；`HL/ftdx101mp.c:97` |
| `.version` | `NEWCAT_VER ".5"` | 同 | `NEWCAT_VER ".22"` | `NEWCAT_VER ".12"` | `HL/ft9000.c:48`；`HL/ftdx101.c:192`；`HL/ftdx101mp.c:81` |

两代 **caps 层的串口参数完全一致**——即"从 caps 看不出差异"。真正的差异在协议内容与运行时 hack 里。

延时注释原文（两台几乎逐字相同，只是宏前缀不同）：

```
HL/ft9000.h:145-148
/* Delay between bytes sent to FT-9000
 * Should not exceed value set in CAT TOT menu (rig default is 10 mSec)
 */
#define FT9000_WRITE_DELAY                    0
```
```
HL/ftdx101.h:196-199
/* Delay between bytes sent
 * Should not exceed value set in CAT TOT menu (rig default is 10 mSec)
 */
#define FTDX101_WRITE_DELAY                    0
```

> `post_write_delay = 5 ms` 的注释只说 "Delay sequential fast writes"（`HL/ft9000.h:151`、`HL/ftdx101.h:202`），没有机型区分。

### 1.2 通用探测器（所有 Yaesu 共用，非机型专属）

```c
HL/yaesu.c:146   static const int rates[] = { 4800, 57600, 9600, 38400, 0 };  /* possible baud rates */
HL/yaesu.c:159-161   port->write_delay = port->post_write_delay = 20;
                     port->parm.serial.stop_bits = 2;
                     port->retry = 1;
HL/yaesu.c:169   port->timeout = 2 * 1000 / rates[rates_idx] + 50;
```
即 Hamlib 在探测阶段用 20ms 写延时 + 2 stop bit + 5 字节 `0xFA` 帧轮询 4 个波特率。

### 1.3 flrig 的实机值（**与 Hamlib 有冲突**）

| 字段 | flrig FTDX-9000 | flrig FTDX-101D | 出处 |
|---|---|---|---|
| `serial_baudrate` | `BR38400` | `BR38400` | `FL/FTdx9000.cxx:180`；`FL/FTdx101D.cxx:191` |
| `stopbits` | **1** | **1** | `FL/FTdx9000.cxx:181`；`FL/FTdx101D.cxx:192` |
| `serial_retries` | 2 | 2 | `FL/FTdx9000.cxx:182`；`FL/FTdx101D.cxx:193` |
| `serial_write_delay` | 0 | 0 | `FL/FTdx9000.cxx:184`；`FL/FTdx101D.cxx:195` |
| `serial_post_write_delay` | **5** | **0** | `FL/FTdx9000.cxx:185`；`FL/FTdx101D.cxx:196` |
| `serial_timeout` | **50** | **50** | `FL/FTdx9000.cxx:187`；`FL/FTdx101D.cxx:198` |
| `serial_rtscts` | true | true | `FL/FTdx9000.cxx:188`；`FL/FTdx101D.cxx:199` |

**冲突清单（必须实测确认，不能只信一方）**

1. **stop bits**：Hamlib 写 2，且自注"手册没写，假定"（`HL/ft9000.c:58`）；flrig 两台都用 1。
2. **timeout**：Hamlib 2000 ms vs flrig 50 ms（差 40 倍）。
3. **post_write_delay**：Hamlib 两台都 5 ms；flrig 只有 9000 是 5 ms，101D 是 **0**——说明"9000 更需要写后延时"这一经验在 flrig 侧成立，而 Hamlib 用统一定值。
4. **retry**：3 vs 2。

---

## 2. 帧与命令构造方式

### 2.1 终止符：都是 `';'`

`newcat` 全部收发都以 `cat_term`（`';'`）切帧：写 `strlen(priv->cmd_str)`，读 `read_string(..., &cat_term, ..., 0, 1)`（`HL/newcat.c:10452-10454`、`HL/newcat.c:11007-11009`）。**未找到**任何 CRLF/`\r\n` 需求或"requires CRLF"注释。

命令可串联成一次 write（`;` 连接），例如：
```c
HL/newcat.c:1469   SNPRINTF(priv->cmd_str, sizeof(priv->cmd_str), "VS%d;BS%02d%c", vfo1, newcat_band_index(rig, freq), cat_term);
HL/newcat.c:1642   SNPRINTF(..., "FT2;BS%02d;FA%09.0f;FT3;", ...);   // FT-991 专用
```

### 2.2 频率字段：9000 = **8 位**，101 = **9 位**（最重要的不兼容点）

**flrig（硬编码，证据最直接）**

```cpp
FL/FTdx9000.cxx:338   cmd = "FA00000000;";            // 8 位
FL/FTdx9000.cxx:339-342  for (int i = 9; i > 1; i--) { cmd[i] += freq % 10; freq /= 10; }
FL/FTdx9000.cxx:329-330  for (size_t n = 2; n < 10; n++) f = f*10 + replystr[p+n] - '0';   // 解析 8 位
FL/FTdx9000.cxx:310   int ret = wait_char(';', 11, 100, "check", ASC);                    // "FA"+8+";" = 11
```
```cpp
FL/FTdx101D.cxx:362   cmd = "FA000000000;";           // 9 位
FL/FTdx101D.cxx:353   for (size_t n = 2; n < 11; n++) ...                                 // 解析 9 位
FL/FTdx101D.cxx:334   int ret = wait_char(';', 12, 100, "check", ASC);                    // "FA"+9+";" = 12
```
同一差异在 `FB`（`FL/FTdx9000.cxx:368` vs `FL/FTdx101D.cxx:393`）上重复。

**Hamlib（不硬编码型号，运行时从 `IF;` 应答长度推断）**

```c
HL/newcat.c:1670   SNPRINTF(priv->cmd_str, sizeof(priv->cmd_str), "F%c%0*"PRIll";", c, priv->width_frequency, (int64_t)freq);
```
`priv->width_frequency` 由 `newcat_get_vfo_mode()` 决定：

```c
HL/newcat.c:10256-10271
    // e.g. FT450 has 27 byte IF response, FT991 has 28 byte if response (one more byte for P2 VFO A Freq)
    switch (strlen(priv->ret_data))
    {
    case 27: offset = 21; priv->width_frequency = 8; break;
    case 30: offset = 24; priv->width_frequency = 9; break; // FTX-1: 5-digit P1, 9-digit P2
    case 41: // FT-991 V2-01 seems to randomly give 13 extra bytes
    case 28: offset = 22; priv->width_frequency = 9; break;
    default:
        rig_debug(RIG_DEBUG_ERR, "%s: incorrect length of IF response, expected 27 or 28, got %d\n", ...);
```
遗留注释（W1HKJ 时代留下，已与实现脱节，注意别被误导）：
```c
HL/newcat.c:1394-1399
    // W1HKJ
    // ...
    // CAT command string for setting frequency requires that 8 digits be sent
    // including leading fill zeros
```

同一 `width_frequency` 开关也决定存储通道写格式（8 位 / 9 位）：
```c
HL/newcat.c:7887   if (priv->width_frequency == 9)
HL/newcat.c:7890       "MW%03d%09d%+.4d%c%c%c%c%c%02u%c%c"
HL/newcat.c:7897       "MW%03d%08d%+.4d%c%c%c%c%c%02u%c%c"      // 8 位分支
```
（读取侧同：`HL/newcat.c:7997`）

> 实作风险：若第三方实现照 Hamlib 那样"靠 `IF;` 应答长度猜位数"，就必须保证 9000 的 `IF;` 应答确实是 27 字节；否则会把 8 位当 9 位。flrig 的做法（按机型硬编码）更安全。

### 2.3 参数域形态：定长 `P1P2P3`（不带 MAIN/SUB）vs 变长（带 MAIN/SUB 选择符）

9000 的命令参数普遍是**固定宽度、且没有主/副接收机选择符**；101 在同样命令上多一个 `P1=0/1` 选择符（甚至多一组字段）。

| 命令 | FTDX-9000 实际发出 | FTDX-101 实际发出 | 出处 |
|---|---|---|---|
| `BP`（手动陷波）set | `BP%03d;`（**3 位，无主副**） | `BP01%03d;` 再把 `cmd_str[2]` 改成 `0/1` | `HL/newcat.c:4851-4861`（9000 分支 4853-4856） |
| `BP` get | `BP;` | `BP01;` → `cmd_str[2]=main_sub` | `HL/newcat.c:5458-5468`（9000 分支 5460-5463） |
| `ML`（监听增益） | `ML%03d;` / get `ML;` | `ML1%03d;` / get `ML1;` | `HL/newcat.c:4873-4880`、`5478-5485` |
| `RM`（表头） | 2 字符 P1：`RM09`(SWR)、`RM07`(ALC)、`RM08`(PO)、`RM06`(COMP)、`RM11`(VD)、`RM10`(ID)、`RM14`(TEMP) | 1 字符 P1：`RM6`、`RM4`、`RM5`、`RM3`、`RM8`、`RM7`、`RM9` | `HL/newcat.c:5323-5497` |
| `SH`（IF 带宽） | `SH%c%02d;`（主副 + 2 位索引，**3 参数**） | `SH%c%d%02d;`（主副 + on 标志 + 2 位，**4 参数**） | `HL/newcat.c:9296-9298` vs `9275-9280` |
| `SD`（键控延时）上限 | 0..5000（与 FT-2000 同支） | 走默认 1..5000 | `HL/newcat.c:4671-4684` |
| `FR`（接收 VFO） | 1 位：`FR0;` / `FR3;`（flrig） | 2 位：`FR01;` / `FR10;`（flrig） | `FL/FTdx9000.cxx:385,393` vs `FL/FTdx101D.cxx:411,420` |
| `FT`（TX VFO） | `FT0/FT1`（Hamlib 不加偏移），flrig 用 `FT2/FT3` | `FT2/FT3`（Hamlib 加 +2） | `HL/newcat.c:8300-8308`；`FL/FTdx9000.cxx:385,418,425`；`FL/FTdx101D.cxx:411,420` |
| 存储通道号 | `MC%03d;`（与 101 相同） | `MC%03d;` | `HL/newcat.c:7485` |

> **`RM` 在两派实现里互相矛盾（重要）**：Hamlib 认为 9000 的 SWR 是 `RM09;`、功率是 `RM08;`（`HL/newcat.c:5325`、`5379`）；flrig 对同一台 9000 却发 `RM6;` 读 SWR（`FL/FTdx9000.cxx:456`）、`RM5;` 读功率（`FL/FTdx9000.cxx:487`）、`SM0;` 读 S 表（`FL/FTdx9000.cxx:440`）。而 flrig 对 101D 用的是同一组 `RM6/RM5/RM4`（`FL/FTdx101D.cxx:493, 520, 546`）——高度怀疑 flrig 的 9000 类直接套用了 101 的索引表。**该点必须用真机抓包确认**，不要以任一方为准。

`FT` 的 Hamlib 分支原文：
```c
HL/newcat.c:8299-8308
    // NOTE: FT-450 only has toggle command so not sure how to definitively set the TX VFO (VS; doesn't seem to help either)
    if (is_ft950 || is_ft2000 || is_ftdx3000 || is_ftdx5000
            || is_ftdx1200 || is_ft991 ||
            is_ftdx10 || is_ftdx101d || is_ftdx101mp)
    {
        // These rigs use numbers 2 and 3 to denote A/B or Main/Sub VFOs - 0 and 1 are for toggling TX function
        p1 = p1 + 2;
    }
```
> 注意：`is_ftdx9000` **不在**这个列表里 → Hamlib 对 9000 发 `FT0;`/`FT1;`；而 flrig 对 9000 发 `FT2;`/`FT3;`。两个开源实现对同一命令的 P1 语义判断相反，这是"必须实测"的分歧点（按注释语义，`FT0/FT1` 是 toggle，不是选择）。

### 2.4 带宽索引表：9000 走"老式 0..31 索引"，101 走"新式逐档表"

```c
HL/newcat.c:9227-9231
    else
    {
        // FT-450, FTDX 9000
        // We need details on the widths here, manuals lack information.
        switch (mode)
        {
```
101 侧则不使用该分支，而是用 `ftdx101_cw_widths` / `ftdx101_ssb_widths` 这两张显式表（`HL/ftdx101.c:37-48`，通过 `priv_caps->cw_widths/ssb_widths` 挂载，`HL/ftdx101.c:63-64`）。

### 2.5 分频（split）与双接收机模型：**结构性不兼容**

| 维度 | FTDX-9000 | FTDX-101D/MP | 出处 |
|---|---|---|---|
| VFO 常量 | `RIG_VFO_A \| RIG_VFO_B` | `RIG_VFO_MAIN \| RIG_VFO_SUB \| RIG_VFO_MEM` | `HL/ft9000.h:39`；`HL/ftdx101.h:32` |
| 是否有 `ST`（split on/off）命令 | **无**（`valid_commands` 中 `ST` 列 = FALSE） | **有**（= TRUE） | `HL/newcat.c:583` 行 `{"ST", TRUE, FALSE, …}` |
| split 实现路径 | 无 `ST` → 退化为 `newcat_set_tx_vfo()`（即 `FT`） | 有 `ST` → `newcat_set_split()` 发 `ST1;/ST0;` | `HL/newcat.c:2843-2846`、`2873-2886`、`8412-8416`、`8439` |
| split 时 VFO 语义 | 沿用"当前 VFO + TX VFO" | 固定 MAIN 收 / SUB 发 | `HL/newcat.c:2816-2821`、`8463-8468` |
| flrig 对应做法 | `"FR0;"` + `"FT3;"`（开）/ `"FT2;"`（关） | `"ST1;"` / `"ST0;"`，读用 `ST;` | `FL/FTdx9000.cxx:411-430`；`FL/FTdx101D.cxx:440-465` |

```c
HL/newcat.c:2816-2821
    else if (is_ftdx101d || is_ftdx101mp || is_ftx1)
    {
        // FTDX101(D/MP) always use Sub VFO for transmit when in split mode
        vfo = RIG_VFO_MAIN;
        tx_vfo = RIG_SPLIT_ON == split ? RIG_VFO_SUB : RIG_VFO_MAIN;
    }
```
```c
HL/newcat.c:10978
        // ST command is not validated -- caused problems on FTDX101D
```
即：9000 时代"split = 选 TX VFO"，101 时代"split = 一个独立开关 + 固定 MAIN/SUB 分工"。第三方实现若沿用 9000 的 `FT` 模型去驱动 101，会得到"TX VFO 切了但机器不认为在 split"的结果。

---

## 3. 支持的 CAT 命令覆盖面差异

### 3.1 `valid_commands[]` 权威矩阵

Hamlib 用一张 15 列表（`HL/newcat.c:479-601`，列头 `481`，结构体定义 `314-332`）逐命令标注机型支持；查表用二分（`HL/newcat.c:8178-8228`）。**注意 113 行只有 14 个初值、3 行有 15 个（`AB/AC/AG`），缺失的 `ft9000Old` 列默认为 0**——所以 "FTDX-9000 Old" 支持的命令只剩 3 个（见 §6）。

对照 `ft9000`（第 6 列）与 `ft101d`（第 10 列）/`ft101mp`（第 12 列）：

**只有 FTDX-9000 有（101 两侧都是 FALSE）**：`DP`、`DS`、`FK`、`MK`、`RO`
**只有 FTDX-101D/MP 有（9000 为 FALSE）**：`AO`、`BA`、`BM`、`DT`、`EM`、`EN`、`FN`、`MB`、`MT`、`NA`、`SS`、`ST`、`SY`、`VR`、`VT`、`VV`、`ZI`
　└ 其中 101D 与 101MP 也不完全一致：**`EM` 只标 101D 为 TRUE；`VR`、`VV` 只标 101MP 为 TRUE**（`HL/newcat.c:511`、`594`、`597`）。其余 14 个两台都是 TRUE。
**两边都有**（节选全量）：`AB AC AG AI AM AN BC BD BI BP BS BU BY CH CN CO CS CT DA DN ED EK EU EX FA FB FR FS FT GT ID IF IS KM KP KR KS KY LK LM MA MC MD MG ML MR MS MW MX NB NL NR OI OS PA PB PC PL PR PS QI QR QS RA RC RD RF RG RI RL RM RS RT RU SC SD SF SH SM SQ SV TS TX UL UP VD VF VG VM VS VX XT`

行列号原文示例：
```c
HL/newcat.c:583    {"ST",     TRUE,  FALSE, FALSE, FALSE,  FALSE,  FALSE,  FALSE,  FALSE,  FALSE,  TRUE,    TRUE,  TRUE,     TRUE, TRUE },
HL/newcat.c:545    {"NA",     TRUE,  TRUE,  TRUE,  TRUE,   TRUE,   FALSE,  TRUE,   TRUE,   TRUE,   TRUE,    TRUE,  TRUE,     TRUE, TRUE },
```
表上方还有一条（现在已过时的）断言：
```c
HL/newcat.c:463-466
/*
 * Even though this table does make a handy reference, it could be deprecated as it is not really needed.
 * All of the CAT commands used in the newcat interface are available on the FT-950, FT-2000, FT-5000, and FT-9000.
```

### 3.2 rig_caps 层的能力差异

| 能力 | FTDX-9000 | FTDX-101D/MP | 出处 |
|---|---|---|---|
| `ext_tokens` / `extlevels`（EX 菜单外露） | **无**（`.priv = NULL`） | 有：roofing filter / keyer / APF freq,width / contour,contour freq,level,width / max power | `HL/ft9000.c:171` vs `HL/ftdx101.c:332-335`、`67-186`、`50-65` |
| `set_rptr_offs` / `get_rptr_offs` | **未绑定**（caps 里没有这两个指针） | 绑定，且 EX 表有 101 条目 `EX010315`(10m)/`EX010316`(6m) | `HL/ftdx101.c:373-374`；`HL/newcat.c:199-202` |
| 9000 在 EX 表里的条目 | **未找到任何 9000 条目**（rptr 表 152-210、antivox 表 243-274 都没有 `NC_RIGID_FTDX9000*`） | 有 | `HL/newcat.c:152-210`、`243-274` |
| `set_clock` / `get_clock` | 无 | 有 | `HL/ftdx101.c:391-392` |
| `send_voice_mem` / `stop_voice_mem` | 无 | 有 | `HL/ftdx101.c:394-395` |
| `has_get_parm` | `RIG_PARM_NONE` | `RIG_PARM_BANDSELECT` | `HL/ft9000.c:69`；`HL/ftdx101.c:213` |
| `chan_list` | 1–99 MEM、100–117 **EDGE**、1–5 MORSE | 1–99 MEM、100–117 MEM(PMS)、501–510 MEM(5MHz)、1–5 VOICE、1–5 MORSE | `HL/ft9000.c:104-110`；`HL/ftdx101.c:260-267`；`HL/ftdx101mp.c:146-153` |
| 模式集 | 无 `AMN/FMN/PKTFMN` | 有 | `HL/ft9000.h:43-49` vs `HL/ftdx101.h:36-43` |
| LEVELS | 无 `NB/STRENGTH/RFPOWER_METER(_WATTS)/COMP_METER/VD_METER/ID_METER/TEMP_METER/USB_AF` | 有 | `HL/ft9000.h:64-72` vs `HL/ftdx101.h:53-63` |
| FUNCS | 无 `MON/MN/TUNER/APF/SYNC` | 有 | `HL/ft9000.h:75-78` vs `HL/ftdx101.h:65-69` |
| 前置放大/衰减器 | `{10}` / **无衰减器** | `{10,20}` / `{6,12,18}` | `HL/ft9000.c:89-90` vs `HL/ftdx101.c:243-244` |
| `targetable_vfo` | 无 `ROOFING`/`COMMON` | 有 `RIG_TARGETABLE_ROOFING`、`RIG_TARGETABLE_COMMON` | `HL/ft9000.c:98` vs `HL/ftdx101.c:252` |
| 天线 | `ANT1–4 + ANT5(RX only)` | `ANT1–3` | `HL/ft9000.h:131`、`HL/newcat.c:4009-4011`（注释 `/* RX only, on FT-2000/FT-5000/FT-9000 */`）；`HL/ftdx101.h:185` |

**caps 撒谎的两处（第三方实现需自行屏蔽）**

1. `FT9000_LEVELS` 里含 `RIG_LEVEL_ANTIVOX`（`HL/ft9000.h:71`），但 ANTIVOX 命令查表没有 9000 条目 → `lookup_antivox_cmd()` 返回 `-RIG_ENAVAIL`（`HL/newcat.c:5443-5446`）。
2. 9000 caps 绑定了 `newcat_set_mem/get_mem/set_channel/get_channel`（`HL/ft9000.c:201-202`、`219-220`），但 `chan_list` 里的 100–117 是 `RIG_MTYPE_EDGE`（只读边沿），写入会 `-RIG_ENAVAIL`（`HL/newcat.c:7784-7785`）。

### 3.3 逐项功能归属（直接回答"哪些只有一边有"）

| 功能 | 9000 | 101 |
|---|---|---|
| 频率/模式/PTT/表头/记忆通道读写 | ✔ | ✔（频率位数与表头索引不同） |
| split | ✔（`FT` 模型） | ✔（`ST` 模型，MAIN/SUB 固定） |
| Clarifier/RIT/XIT（`RT`/`XT`） | ✔ | ✔ |
| CTCSS（`CT`/`CN` + tone/sql API） | ✔ | ✔（两者 `.dcs_list` 都是 NULL → 无 DCS） |
| 窄带 `NA` | ✘ | ✔ |
| 中频带宽 `SH` | ✔（3 参数） | ✔（4 参数 + 逐档宽度表） |
| Roofing filter（`RF`） | ✘（无 `priv` 表） | ✔（6 档 + `get_value` 映射） |
| APF / Contour（`IS`/`CO`） | ✘ | ✔ |
| `AO`(APF offset)、`VT`、`VV`、`SY`、`ZI`、`EM`、`EN`、`FN`、`MB`、`MT`、`SS`、`VR`、`BA`、`BM`、`DT` | ✘ | ✔ |
| `DP`、`DS`、`FK`、`MK`、`RO` | ✔ | ✘ |
| 时钟同步（`set_clock`） | ✘ | ✔ |
| 语音记忆播放 | ✘ | ✔ |
| 频谱/瀑布（scope/spectrum） | **未找到** | **未找到** |

关于频谱：Hamlib 全 Yaesu 后端**没有任何** scope/spectrum 实现（`grep -i scope` 在 `rigs/yaesu/*` 只命中一条无关注释 `HL/newcat.c:444`；无 `get_spectrum`/`get_spectrum_data` 绑定）；flrig 2.0.0 的 `FTdx9000.cxx` / `FTdx101D.cxx` 里也搜不到 `scope|spectrum|SS0|SS1`。→ **两台机在开源实现里都没有频谱读取，无法据此比较**。

关于 EX 菜单：Hamlib 没有"通用 EX 浏览器"，只有写死的 EX 用途：60m 例外 `EX0301`（`HL/newcat.c:1142`）、rptr offset `EX0103xx`（`HL/newcat.c:199-202`）、ANTIVOX（`HL/newcat.c:252-270`）、开机时改 CAT 超时 `EX0291/EX0271/EX05071/EX0321/EX0391/EX0331/EX0301091`（`HL/newcat.c:898-913`）。其中**没有一条属于 FTDX-9000**。

---

## 4. 已知 workaround / 注释里的坑（原文摘录）

### 4.1 `AI;` 被当作 FTDX-9000 的"健康检查"命令（最重要的 9000 专属 hack）

```c
HL/newcat.c:10938-10940
    /* pick a basic quick query command for verification */
    char const *const verify_cmd = RIG_MODEL_FT9000 == rig->caps->rig_model ?
                                   "AI;" : "ID;";
```
```c
HL/newcat.c:10818-10820
    const char *verify_cmd = RIG_MODEL_FT9000 == rig->caps->rig_model ?
                             "AI;" : "ID;";
```
即：所有 `newcat_set_cmd` 的"写后验证"查询，**只有 FTDX-9000 用 `AI;`，其余机型（含 101）用 `ID;`**。
源码**没有**给出原因注释（**未找到** "FTDX9000 doesn't answer ID" 之类的原文）。可直接利用的事实是：写 9000 时不要用 `ID;` 做同步点，用 `AI;` 更稳。

### 4.2 AI（Auto Information）模式

```c
HL/newcat.c:874-879
    /* Currently we cannot cope with AI mode so turn it off in case
       last client left it on */
    if (priv->trn_state > 0)
    {
        newcat_set_trn(rig, RIG_TRN_OFF);
    }
```
```c
HL/newcat.c:7725-7728
        // if we failed to get AI we turn it off and try again
        SNPRINTF(priv->cmd_str, sizeof(priv->cmd_str), "%s0%c", command, cat_term);
        hl_usleep(500 * 1000); // is 500ms enough for the rig to stop sending info?
```
两台机 caps 都把 `.transceive` 设为 `RIG_TRN_OFF`，并各留一句"以后可能开启"：
```c
HL/ft9000.c:99     .transceive =         RIG_TRN_OFF,        /* May enable later as the 9000 has an Auto Info command */
HL/ftdx101.c:253   .transceive =         RIG_TRN_OFF, /* May enable later as the FTDX101 has an Auto Info command */
```
flrig 两台机在 `initialize()` 里都显式发 `AI0;`：`FL/FTdx9000.cxx:165-167`、`FL/FTdx101D.cxx:175-178`（`showresp(WARN, ASC, "Auto Info OFF", cmd, replystr)`）。

### 4.3 9000 专属：第二次 `VS;` 会被当成静音请求

```c
HL/newcat.c:10649-10657
    else if ((strncmp(priv->cmd_str, "VS", 2) == 0) && (strlen(priv->cmd_str) > 3))
    {
        strcpy(valcmd, "VS;");

        // Some models treat the 2nd VS as a mute request
        if (is_ftdx3000 || is_ftdx9000)
        {
            strcpy(valcmd, "");
        }
    }
```

### 4.4 9000 专属：老机型没有 `VS` 命令

```c
HL/ft9000.c:370
//    .set_vfo =            newcat_set_vfo, // old FTDX9000 does not have VS command
//    .get_vfo =            newcat_get_vfo,
```
（注意：这是 **"FTDX-9000 Old"** 那份 caps 里被注释掉的行；新版 `ft9000_caps` 是绑定 `newcat_set_vfo` 的，`HL/ft9000.c:185-186`。所以第三方不能假设"FTDX-9000 一定有 `VS`"。）

### 4.5 FTDX-101 专属：PTT 时不能改非 TX VFO

```c
HL/newcat.c:1319-1333
    // some rigs like FTDX101D cannot change non-TX vfo freq
    // but they can change the TX vfo
    if ((is_ftdx101d || is_ftdx101mp) && cache.ptt == RIG_PTT_ON)
    {
        ...
        // when in split we can change VFOB but not VFOA
        if (cache.split == RIG_SPLIT_ON && target_vfo == '0') { RETURNFUNC(-RIG_ENTARGET); }

        // when not in split we can't change VFOA at all
        if (cache.split == RIG_SPLIT_OFF && target_vfo == '0') { RETURNFUNC(-RIG_ENTARGET); }

        if (vfo != cache.tx_vfo) { RETURNFUNC(-RIG_ENTARGET); }
    }
```

### 4.6 FTDX-101 专属：70cm 必须先关天调（安全相关）

```c
HL/newcat.c:1291-1296
    if ((is_ftdx101d || is_ftdx101mp) && (freq >= 70000000 && freq <= 70499999))
    {
        // ensure the tuner is off for 70cm -- can cause damage to the rig
        newcat_set_func(rig, RIG_VFO_A, RIG_FUNC_TUNER, 0);
        hl_usleep(100 * 1000); // give it a chance to turn off
    }
```

### 4.7 延时/重试类坑

```c
HL/newcat.c:10990-10995
        if (strncmp(priv->cmd_str, "BS", 2) == 0)
        {
            // the BS command needs time to do its thing
            hl_usleep(500 * 1000);
            priv->cache_start.tv_sec = 0; // invalidate the cache
        }
```
```c
HL/newcat.c:1485   hl_usleep(500 * 1000); // wait for BS to do its thing and swap back
HL/newcat.c:1509   hl_usleep(500 * 1000); // wait for BS to do its thing
```
```c
HL/newcat.c:10543-10544
                // DX3000 was taking 1.6 seconds in certain command sequences
                hl_usleep(600 * 1000); // 600ms wait should cover most cases hopefully
```
```c
HL/newcat.c:10598-10600
    // For example the FT-2000 can't do a FA set followed by an immediate read
    // We were using "ID" to verify the command but rig.c now does
    // a verification of frequency and retries if it doesn't match
```

### 4.8 应答长度不齐（101 的返回比 9000 长）

```c
HL/newcat.c:5627   // Some rigs like FTDX101 have 6-byte return so we just truncate
```
（同句在 `HL/newcat.c:5645, 5666, 5708, 5726, 5744` 重复出现——说明 101 的 `AG/PA/RA…` 类答复字段比老机型多 1 字节。）

### 4.9 `?;` 语义与"拒绝 vs 忙"

```c
HL/newcat.c:10515-10532
                /* The ? response is ambiguous and undocumented by Yaesu, but for get commands it seems to
                 * indicate that the rig rejected the command because the state of the rig is not valid ...
                 * - MR and MC commands are rejected when referring to an _empty_ memory channel ...
                 * Followup 20201213 FTDX3000 FB; command returning ?; so do NOT abort
```
`MR`/`MC` 读空通道会回 `?;`（`HL/newcat.c:7905-7907` 里用 `question_mark_response_means_rejected = 1` 把 `?;` 判为 rejected）。两台机语义相同，非差异点，但会影响记忆通道读取实现。

### 4.10 其他值得注意的注释

- `HL/newcat.c:3925-3931`（FTDX-101D 的 ANT3 现状与未来 EX 地址）
  ```c
  /* If we ever want to support ANT3 better on the FTDX101D
  Maybe make ANT_4/5/6/7?  Since firmware version 201906
  EX0301030   => RX 3 - TX 3  => MONITOR [3]
  ...
  ```
- `HL/newcat.c:1228`：`// and we can't run split mode on 60M memory mode either`
- `HL/newcat.c:1149-1152`：60m 例外只对"美国区"生效
  ```c
  // 01 is the only exception so far -- others may be like UK and have full control too
  if (strncmp(&priv->ret_data[6], "01", 2) != 0) { return 0; } // no exception
  // so now we should have a rig that has fixed memory channels 501-510 in USB/CW-U mode
  ```
- `HL/newcat.h:60-63`：缓冲 129 字节、默认读超时 `NEWCAT_DATA_LEN * 5`
- `HL/ft9000.h:85`：`// Borrowed from FLRig -- Thanks to Dave W1HKJ`（9000 的功率表标定来自 flrig，`HL/ft9000.h:86-102`）

---

## 5. 结论：两代协议的关键不兼容点清单（实作角度）

1. **频率字段宽度**：9000 = 8 位，101 = 9 位。影响 `FA`/`FB`/`MW`/`MR`，以及 `IF;` 应答解析偏移（27 vs 28 字节）。**这是最容易写错、且错误表现为"频率整体差 10 倍/解析错位"的一条。**
2. **split 机制**：9000 无 `ST`，用 `FT`(TX VFO) + `FR`(RX VFO) 组合；101 有 `ST0/ST1`，且 split 时固定 MAIN 收 / SUB 发。两者不能共用一套 split 状态机。
3. **双接收机命名与选择符**：9000 = A/B 且多数命令**不带**主副选择符（`BP%03d`、`ML%03d`）；101 = MAIN/SUB 且**必须**带 `P1=0/1`（`BP01%03d`→改写第 3 字节、`ML1%03d`、`SH` 多 1 字符）。
4. **`RM` 表头索引整体重编号**：Hamlib 里 9000 用两位数（`RM06/07/08/09/10/11/14`），101 用一位数（`RM3/4/5/6/7/8/9`）；同一个"读 SWR"在 9000 是 `RM09;`、在 101 是 `RM6;`。**但 flrig 对 9000 也发 `RM6;`**（见 §2.3 冲突提示）→ "两代索引不同"这一结论 Hamlib 与 flrig 不一致，**必须实测**。
5. **EX 菜单索引长度**：老世代 3 字母（`EX057`/`EX176`）或 4 位（`EX0904`）；101 世代 5 位（`EX010315`/`EX010316`/`EX0301xx`）。且 9000 在 Hamlib/flrig 里**没有任何 EX 项被封装**。
6. **`FR` 位数**：`FR0;/FR3;`（1 位）→ `FR01;/FR10;`（2 位，同时选 RX/TX）。`FT` 的 P1 语义也从"toggle(0/1)"变成"选择(2/3)"。
7. **能力面代差**（101 新增、9000 完全无）：roofing filter `RF`、窄带 `NA`、APF `IS`/`AO`、Contour `CO`、`VT/VV/SS/SY/ZI/EM/EN/FN/MB/MT/BA/BM/DT/VR`、时钟同步、语音记忆、5MHz/PMS 存储区、`RIG_PARM_BANDSELECT`。
8. **9000 独有命令**：`DP`、`DS`、`FK`、`MK`、`RO`（101 侧无）。
9. **握手/端口参数"看起来一样、实测可能不一样"**：Hamlib 两台都是 `8N2 + RTS/CTS + write_delay 0 + post_write_delay 5 + timeout 2000 + retry 3`；flrig 两台都是 `8N1 + RTS/CTS + write_delay 0 + timeout 50 + retry 2`，但 `post_write_delay` 9000=5 / 101=0。**stop bits 与 timeout 必须实测**（Hamlib 自己标注 stop bits 是"假定"）。
10. **同步/健康检查命令**：9000 用 `AI;` 做写后验证，其余用 `ID;`；且 9000 上"第二次 `VS;` 会被当静音"。第三方实现要对这两点做机型分支，否则会出现"偶发静音"或"写命令验证超时"。

---

## 6. 明确的"未找到"与实现缺陷（不要照抄）

1. **频谱/瀑布**：Hamlib `rigs/yaesu/*` 无 `get_spectrum`/`get_spectrum_data`/scope 实现；flrig 2.0.0 这两份 backend 也无 `SS`/scope 代码。→ 无法比较，**未找到**。
2. **"FTDX9000 doesn't answer …" 类注释**：**未找到**。最接近的只有 §4.1 的 `AI;`/`ID;` 二选一（无注释解释原因）。
3. **"requires CRLF" 类注释**：**未找到**；终止符统一是 `';'`。
4. **"38400 not supported" 类注释**：**未找到**；两台 caps 的 `serial_rate_max` 都是 38400，flrig 默认就用 `BR38400`。
5. **FTDX-9000 Old 在 newcat 中实际不可用（源码缺陷，勿模仿）**：
   - `RIG_MODEL_FT9000OLD` 只在 `HL/riglist.h:176` 定义（`RIG_MODEL_FT9000OLD`），而 `HL/newcat.c:460` 写成 `#define is_ftdx9000Old (RIG_MODEL_FTD000OLD==rig->caps->rig_model)` —— **标识符拼错（`FTD000OLD`）**；`git grep FTD000OLD` 全树只此一处，该宏从未被使用。
   - `newcat_valid_command()` 的"已知机型"白名单（`HL/newcat.c:8165-8171`）与分派链（`HL/newcat.c:8205-8218`）**都不含 `RIG_MODEL_FT9000OLD`** → 该型号所有命令一律 `FALSE`/`-RIG_ENAVAIL`。
   - `valid_commands[]` 也无该列有效数据（113 行只有 14 个初值，见 §3.1）。
6. **flrig 无独立 101MP backend**：`src/rigs/yaesu/` 下只有 `FTdx101D.cxx`（类 `RIG_FTdx101D`），101D/101MP 共用；**未找到** `FTDX101MP.cxx`。因此"101MP 与 101D 的 CAT 差异"在开源实现中**没有体现**（Hamlib 侧差异也仅限功率表标定与 200W 量程：`HL/ftdx101mp.c:142-143`、`HL/ftdx101.h:111-146`）。
7. **`FT` 的 P1 语义、`RM` 的索引编号，两个实现互相矛盾**（`FT`：Hamlib 对 9000 发 `FT0/FT1`，flrig 发 `FT2/FT3`；`RM`：Hamlib 对 9000 发 `RM09/RM08`，flrig 发 `RM6/RM5`）——见 §2.3，**需实测**，不要以任一方为准。

---

## 附录：复现命令

```bash
# Hamlib 主来源
git clone --depth 1 https://github.com/Hamlib/Hamlib "$TMP/hamlib_src"
git -C "$TMP/hamlib_src" log -1 --format='%H %ad %s'
sed -n '40,80p'  "$TMP/hamlib_src/rigs/yaesu/ft9000.c"      # 9000 串口 caps
sed -n '187,215p' "$TMP/hamlib_src/rigs/yaesu/ftdx101.c"    # 101D 串口 caps
sed -n '479,601p' "$TMP/hamlib_src/rigs/yaesu/newcat.c"     # valid_commands 矩阵
sed -n '10924,10945p' "$TMP/hamlib_src/rigs/yaesu/newcat.c" # AI;/ID; 验证命令

# flrig 第二来源（本机 checkout 失败时用 git show）
git clone --depth 1 https://github.com/w1hkj/flrig "$TMP/flrig_src"
git -C "$TMP/flrig_src" show HEAD:src/rigs/yaesu/FTdx9000.cxx  > FTdx9000.cxx
git -C "$TMP/flrig_src" show HEAD:src/rigs/yaesu/FTdx101D.cxx  > FTdx101D.cxx
diff <(grep -n 'FA0000' FTdx9000.cxx) <(grep -n 'FA0000' FTdx101D.cxx)
```
