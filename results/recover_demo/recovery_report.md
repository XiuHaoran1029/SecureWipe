# 文件恢复（雕刻）扫描报告

- 扫描源：`C:\Users\18107\XiaomiMiMoProjects\数据安全期末\data\testdata\recover_demo\disk.img`
- 扫描字节数：8,388,608 B（8.0 MB）
- 耗时：36 ms
- 检出特征串（SECRET_MARKER）：**2 个**
- 雕刻命中总数：3

## 一、特征串命中（演示样本残留）

| 特征串 | 偏移 | 判定 |
|---|---|---|
| `SECRET_MARKER_TXT_0001` | 4,096 | **内容可恢复** |
| `SECRET_MARKER_DOCX_0001` | 12,292 | **内容可恢复** |

## 二、二进制雕刻命中（按文件魔数）

| 类型 | 偏移 | 提取大小 | 输出文件 |
|---|---|---|---|
| ZIP/DOCX | 12,288 | 16,764,928 B | carved_00003000_ZIP_DOCX.zip |
