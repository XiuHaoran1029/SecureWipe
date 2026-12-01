# 恢复对比实验报告：普通删除 vs 安全擦除

- 生成时间：2026-12-01T16:20:40+08:00
- 平台：Windows-11-10.0.26200-SP0
- Python：3.12.13
- 图表中文字体：Microsoft YaHei

## 一、实验目的

回答两个问题：
1. 普通 `os.remove` 之后，文件内容还能不能在磁盘上被找到？
2. 多轮覆写擦除之后，同样的扫描还能不能检出原始内容？

## 二、方法一：真实文件系统层

对 `samples/` 中每种样本各复制一份，分别执行普通删除与三种擦除，再从应用程序视角检查文件是否可读：

| 样本 | 处理方式 | 文件消失 | 应用可读 | 引擎成功 | 耗时(ms) |
|---|---|---|---|---|---|
| 客户名单_01.txt | plain_delete | True | False |  | 0 |
| 客户名单_01.txt | erase_single | True | False | True | 3 |
| 客户名单_01.txt | erase_dod3 | True | False | True | 7 |
| 客户名单_01.txt | erase_random_n3 | True | False | True | 7 |
| 证件照_01.jpg | plain_delete | True | False |  | 0 |
| 证件照_01.jpg | erase_single | True | False | True | 3 |
| 证件照_01.jpg | erase_dod3 | True | False | True | 7 |
| 证件照_01.jpg | erase_random_n3 | True | False | True | 7 |
| 合同草案_01.docx | plain_delete | True | False |  | 0 |
| 合同草案_01.docx | erase_single | True | False | True | 10 |
| 合同草案_01.docx | erase_dod3 | True | False | True | 7 |
| 合同草案_01.docx | erase_random_n3 | True | False | True | 7 |
| 归档包_01.zip | plain_delete | True | False |  | 0 |
| 归档包_01.zip | erase_single | True | False | True | 9 |
| 归档包_01.zip | erase_dod3 | True | False | True | 7 |
| 归档包_01.zip | erase_random_n3 | True | False | True | 7 |
| 员工台账_01.csv | plain_delete | True | False |  | 0 |
| 员工台账_01.csv | erase_single | True | False | True | 3 |
| 员工台账_01.csv | erase_dod3 | True | False | True | 7 |
| 员工台账_01.csv | erase_random_n3 | True | False | True | 7 |

**这一层的结论是「看起来一样」**：无论普通删除还是安全擦除，文件都对应用程序消失，`open()` 一律 `FileNotFoundError`。真正的差别在文件系统未分配簇里 —— 而读取未分配簇需要 raw 卷句柄（Windows 需管理员权限），课程环境不具备，因此用下节的模拟盘把该层变成可观测实验。

## 三、方法二：模拟原始磁盘镜像（主证据）

镜像布局：头部 4096B 为 JSON 索引（文件名/偏移/大小/是否分配），数据区从 4096B 开始按 4096B 簇对齐，镜像总大小 32MB。

各组操作与真实语义一一对应：

| 组 | 对索引 | 对数据簇 |
|---|---|---|
| 普通删除 | 清空索引项（模拟 unlink） | 原样保留 |
| 安全擦除 | 覆写完成后清空索引项 | 用 `eraser.algorithms` 真实算法覆写 + flush + fsync |

扫描方式：把整个镜像当字节流，检索每个样本唯一的 `SECRET_MARKER_*` 特征串以及文件魔数（JPEG `FFD8FF`、ZIP/DOCX `PK\x03\x04`），命中即判定「仍可恢复」。

### 3.1 分组汇总

| 处理方式 | 样本数 | 可恢复数 | 可恢复率 | 特征串命中次数 |
|---|---|---|---|---|
| 普通删除（仅清索引） | 11 | 11 | 100.0% | 72 |
| 安全擦除 single ×1 | 11 | 0 | 0.0% | 0 |
| 安全擦除 dod3 ×3 | 11 | 0 | 0.0% | 0 |
| 安全擦除 random_n ×3 | 11 | 0 | 0.0% | 0 |

![恢复对比](recover_chart.png)

### 3.2 逐文件结果

| 处理方式 | 文件 | 大小 | 特征命中 | 首次命中偏移 | 魔数命中 | 可恢复 |
|---|---|---|---|---|---|---|
| plain_delete | 客户名单_01.txt | 2.2 KB | 1 | 4134 | 0 | 是 |
| plain_delete | 客户名单_02.txt | 2.2 KB | 1 | 8230 | 0 | 是 |
| plain_delete | 证件照_01.jpg | 3.5 KB | 1 | 12294 | 1 | 是 |
| plain_delete | 证件照_02.jpg | 3.5 KB | 1 | 16390 | 1 | 是 |
| plain_delete | 合同草案_01.docx | 2.2 KB | 2 | 21623 | 4 | 是 |
| plain_delete | 合同草案_02.docx | 2.2 KB | 2 | 25719 | 4 | 是 |
| plain_delete | 归档包_01.zip | 4.3 KB | 1 | 28739 | 2 | 是 |
| plain_delete | 归档包_02.zip | 4.3 KB | 1 | 36931 | 2 | 是 |
| plain_delete | 员工台账_01.csv | 1.9 KB | 30 | 45129 | 0 | 是 |
| plain_delete | 员工台账_02.csv | 1.9 KB | 30 | 49225 | 0 | 是 |
| plain_delete | big_blob_5mb.dat | 5.0 MB | 2 | 53248 | 0 | 是 |
| erase_single | 客户名单_01.txt | 2.2 KB | 0 | — | 0 | 否 |
| erase_single | 客户名单_02.txt | 2.2 KB | 0 | — | 0 | 否 |
| erase_single | 证件照_01.jpg | 3.5 KB | 0 | — | 0 | 否 |
| erase_single | 证件照_02.jpg | 3.5 KB | 0 | — | 0 | 否 |
| erase_single | 合同草案_01.docx | 2.2 KB | 0 | — | 0 | 否 |
| erase_single | 合同草案_02.docx | 2.2 KB | 0 | — | 0 | 否 |
| erase_single | 归档包_01.zip | 4.3 KB | 0 | — | 0 | 否 |
| erase_single | 归档包_02.zip | 4.3 KB | 0 | — | 0 | 否 |
| erase_single | 员工台账_01.csv | 1.9 KB | 0 | — | 0 | 否 |
| erase_single | 员工台账_02.csv | 1.9 KB | 0 | — | 0 | 否 |
| erase_single | big_blob_5mb.dat | 5.0 MB | 0 | — | 0 | 否 |
| erase_dod3 | 客户名单_01.txt | 2.2 KB | 0 | — | 0 | 否 |
| erase_dod3 | 客户名单_02.txt | 2.2 KB | 0 | — | 0 | 否 |
| erase_dod3 | 证件照_01.jpg | 3.5 KB | 0 | — | 0 | 否 |
| erase_dod3 | 证件照_02.jpg | 3.5 KB | 0 | — | 0 | 否 |
| erase_dod3 | 合同草案_01.docx | 2.2 KB | 0 | — | 0 | 否 |
| erase_dod3 | 合同草案_02.docx | 2.2 KB | 0 | — | 0 | 否 |
| erase_dod3 | 归档包_01.zip | 4.3 KB | 0 | — | 0 | 否 |
| erase_dod3 | 归档包_02.zip | 4.3 KB | 0 | — | 0 | 否 |
| erase_dod3 | 员工台账_01.csv | 1.9 KB | 0 | — | 0 | 否 |
| erase_dod3 | 员工台账_02.csv | 1.9 KB | 0 | — | 0 | 否 |
| erase_dod3 | big_blob_5mb.dat | 5.0 MB | 0 | — | 0 | 否 |
| erase_random_n3 | 客户名单_01.txt | 2.2 KB | 0 | — | 0 | 否 |
| erase_random_n3 | 客户名单_02.txt | 2.2 KB | 0 | — | 0 | 否 |
| erase_random_n3 | 证件照_01.jpg | 3.5 KB | 0 | — | 0 | 否 |
| erase_random_n3 | 证件照_02.jpg | 3.5 KB | 0 | — | 0 | 否 |
| erase_random_n3 | 合同草案_01.docx | 2.2 KB | 0 | — | 0 | 否 |
| erase_random_n3 | 合同草案_02.docx | 2.2 KB | 0 | — | 0 | 否 |
| erase_random_n3 | 归档包_01.zip | 4.3 KB | 0 | — | 0 | 否 |
| erase_random_n3 | 归档包_02.zip | 4.3 KB | 0 | — | 0 | 否 |
| erase_random_n3 | 员工台账_01.csv | 1.9 KB | 0 | — | 0 | 否 |
| erase_random_n3 | 员工台账_02.csv | 1.9 KB | 0 | — | 0 | 否 |
| erase_random_n3 | big_blob_5mb.dat | 5.0 MB | 0 | — | 0 | 否 |

## 四、结论

1. **普通删除 = 只删目录项**：11 个样本中有 11 个的特征串完整留在镜像数据区，可恢复率 **100.0%**，内容与删除前逐字节一致。这正是「删除了但没删干净」的成因。
2. **安全擦除 single ×1**：可恢复率 **0.0%**（0/11），数据簇已被随机/固定字节覆盖，特征串与文件结构均无法检出。
3. **安全擦除 dod3 ×3**：可恢复率 **0.0%**（0/11），数据簇已被随机/固定字节覆盖，特征串与文件结构均无法检出。
4. **安全擦除 random_n ×3**：可恢复率 **0.0%**（0/11），数据簇已被随机/固定字节覆盖，特征串与文件结构均无法检出。
5. 覆写遍数越多，残留概率越低，但收益递减；single 已足以破坏明文特征，dod3 主要提供「固定模式 + 随机」的多重覆盖冗余，用于满足合规条款的技术要求。
6. 由此可以给出可核验的结论：**在 HDD 等可寻址介质上，覆写擦除能显著降低恢复可能性；普通删除不能**。

## 五、局限性与适用条件

- **SSD / NVMe**：受 wear-leveling 与 FTL 影响，逻辑地址覆写不保证命中全部物理块；应配合 ATA Secure Erase / NVMe Format 或 crypto-erase。
- **日志结构文件系统 / 快照 / 备份**：副本不受本次覆写约束，需同时处理快照与备份链。
- **云存储 / 网络盘**：客户端覆写无法触及服务端多副本，需依赖服务商销毁接口。
- **本实验的模拟盘**：验证的是算法语义与残留可观测性，不等价于特定厂商固件的真实行为；镜像大小与簇大小均写入 `raw_image.csv` 以便复现。

## 六、真实磁盘上的手工复现（可选）

若要在真实磁盘上复核本结论（需 Windows 管理员权限，且**只对测试盘/测试分区**操作）：
1. 新建 `samples/` 副本，记录文件 SHA-256；
2. 组 1 用 `Shift+Delete` 删除，组 2 用 `python main.py erase <dir> --algo dod3 --yes`；
3. 安装 Recuva / PhotoRec，选择「深度扫描」，扫描该分区；
4. 组 1 应能列出被删文件并预览出原文，组 2 应无法预览或内容为乱码；
5. 截图与恢复列表一并放入报告附件。

> 注意：不要在系统盘、SSD 主分区上做破坏性实验；实验前先备份。
