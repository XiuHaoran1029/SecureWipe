#!/usr/bin/env python3
"""生成《项目报告》Word 文档。

格式要求：中文宋体小四、英文 Times New Roman 小四、黑色。
用法：python docs/generate_report.py
"""

from __future__ import annotations

import platform
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "项目报告.docx"

ZH_FONT = "宋体"
EN_FONT = "Times New Roman"
BODY_PT = 12  # 小四
BLACK = RGBColor(0, 0, 0)


# ---------------- 字体工具 ----------------

def style_font(style, size_pt, bold=False, name_en=EN_FONT, name_zh=ZH_FONT):
    style.font.name = name_en
    style.font.size = Pt(size_pt)
    style.font.bold = bold
    style.font.color.rgb = BLACK
    rPr = style.element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:ascii"), name_en)
    rFonts.set(qn("w:hAnsi"), name_en)
    rFonts.set(qn("w:eastAsia"), name_zh)


def run_font(run, size_pt=BODY_PT, bold=False, name_en=EN_FONT, name_zh=ZH_FONT):
    run.font.name = name_en
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.color.rgb = BLACK
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:ascii"), name_en)
    rFonts.set(qn("w:hAnsi"), name_en)
    rFonts.set(qn("w:eastAsia"), name_zh)


def para(doc, text, size=BODY_PT, bold=False, align=None, indent=True,
         space_before=0, space_after=6, line_spacing=1.5):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    pf = p.paragraph_format
    if indent:
        pf.first_line_indent = Pt(size * 2)
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line_spacing
    r = p.add_run(text)
    run_font(r, size, bold)
    return p


def heading(doc, text, level=1):
    sizes = {0: 22, 1: 16, 2: 14, 3: 12}
    p = doc.add_paragraph(style=f"Heading {level}" if level else "Title")
    r = p.add_run(text)
    run_font(r, sizes[level], bold=True)
    p.paragraph_format.space_before = Pt(12 if level <= 1 else 8)
    p.paragraph_format.space_after = Pt(6)
    if level == 0:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def bullet(doc, text, size=BODY_PT):
    p = doc.add_paragraph(style="List Bullet")
    r = p.add_run(text)
    run_font(r, size)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(3)
    return p


def add_table(doc, header, rows, widths=None, font_pt=10.5):
    table = doc.add_table(rows=1 + len(rows), cols=len(header))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, name in enumerate(header):
        cell = table.rows[0].cells[i]
        cell.text = ""
        r = cell.paragraphs[0].add_run(name)
        run_font(r, font_pt, bold=True)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    for ri, row in enumerate(rows, start=1):
        for ci, val in enumerate(row):
            cell = table.rows[ri].cells[ci]
            cell.text = ""
            r = cell.paragraphs[0].add_run(str(val))
            run_font(r, font_pt)
    return table


def add_picture(doc, path, width_cm=14, caption=None):
    doc.add_picture(str(path), width=Cm(width_cm))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    if caption:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(caption)
        run_font(r, 10.5)
        p.paragraph_format.space_after = Pt(10)


def page_break(doc):
    doc.add_page_break()


# ---------------- 文档样式 ----------------

def setup(doc):
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = sec.bottom_margin = Cm(2.54)
    sec.left_margin = sec.right_margin = Cm(3.18)

    style_font(doc.styles["Normal"], BODY_PT)
    doc.styles["Normal"].paragraph_format.line_spacing = 1.5
    for lvl, size in [(1, 16), (2, 14), (3, 12)]:
        style_font(doc.styles[f"Heading {lvl}"], size, bold=True)
    for name in ("List Bullet", "List Number"):
        style_font(doc.styles[name], BODY_PT)

    # 页脚页码
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run()
    run_font(run, 10.5)
    for tag, attr, txt in [
        ("w:fldChar", ("w:fldCharType", "begin"), None),
        ("w:instrText", None, "PAGE"),
        ("w:fldChar", ("w:fldCharType", "end"), None),
    ]:
        el = OxmlElement(tag)
        if attr:
            el.set(qn(attr[0]), attr[1])
        if txt:
            el.text = txt
        run._r.append(el)


# ==================== 正文内容 ====================

def cover(doc):
    for _ in range(5):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("面向敏感文件的安全擦除与销毁验证工具")
    run_font(r, 26, bold=True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("设计与实现")
    run_font(r, 26, bold=True)
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("数 据 安 全 课 程 项 目 报 告")
    run_font(r, 18, bold=True)
    for _ in range(6):
        doc.add_paragraph()
    for line in ["项目名称：SecureWipe", "技术栈：Python 3.10+ · FastAPI · Vue 3",
                 "成 员：成员 A / 成员 B / 成员 C / 成员 D", "日 期：2026 年 12 月"]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(line)
        run_font(r, 14)
    page_break(doc)


def abstract(doc):
    heading(doc, "摘  要", 1)
    para(doc, "数据在生命周期末端若仅做普通删除，文件内容仍可通过恢复工具还原，"
              "造成敏感信息泄露。《数据安全法》《个人信息保护法》及行业数据销毁规范"
              "均要求对到期数据执行不可恢复的安全清除，并保留可核验的销毁证据。"
              "本项目设计并实现了一款面向敏感文件的安全擦除与销毁验证工具 SecureWipe："
              "提供单遍随机、DoD 5220.22-M 风格三遍覆写、可配置 N 遍随机三类擦除算法，"
              "每轮覆写后强制 flush 与 fsync 落盘；为每个被擦除文件生成销毁证明，"
              "以 SHA-256 哈希链衔接记录并支持篡改检测；全部操作留痕审计。"
              "系统提供 CLI 与 Web 双入口，并附带一键启动脚本与文件雕刻恢复工具。"
              "测试结果表明：普通删除的测试文件 100% 可被恢复扫描检出，"
              "经安全擦除后检出率为 0%；100 MB 文件三遍覆写耗时约 350 ms，"
              "满足性能要求。报告同时讨论了方案在 SSD、快照与云存储场景下的适用边界。")
    para(doc, "关键词：数据销毁；安全擦除；多轮覆写；销毁证明；哈希链；恢复对抗", bold=True)
    page_break(doc)


def sec_background(doc):
    heading(doc, "一、项目背景与目标", 1)
    heading(doc, "1.1 项目背景", 2)
    para(doc, "文件删除通常只是清除目录项与索引，数据簇内容仍保留在存储介质的未分配区域，"
              "攻击者或数据恢复工具可轻易还原。在企业到期文件销毁、共享副本回收、"
              "离职设备敏感文件清理等场景中，这一残留风险直接构成敏感信息泄露渠道。"
              "《数据安全法》《个人信息保护法》明确要求个人信息处理者在保存期限届满后"
              "删除或匿名化处理个人信息；行业数据销毁规范进一步要求采用覆写类技术"
              "保证不可恢复，并形成可核验的销毁记录。")
    heading(doc, "1.2 项目目标", 2)
    bullet(doc, "构建可运行、可复现、可验证的安全擦除工具原型（CLI + Web 界面）。")
    bullet(doc, "实现核心机制：多轮覆写擦除；扩展销毁证明（哈希链 + 可选签名）作为附加机制。")
    bullet(doc, "通过功能测试、恢复对抗测试与性能测试，验证方案有效性并分析适用边界。")
    bullet(doc, "形成完整交付物：源代码、项目报告、运行说明、答辩材料、成员分工说明。")


def sec_requirements(doc):
    heading(doc, "二、需求分析", 1)
    heading(doc, "2.1 场景与数据", 2)
    para(doc, "目标场景为企业到期文件销毁、共享副本回收、离职设备敏感文件清理。"
              "数据类型覆盖文本、图片、Office 文档、压缩包等通用文件，"
              "全部使用小组自构造的公开模拟数据，禁止真实敏感数据。"
              "合规约束方面，工具仅在本地测试环境操作，"
              "并提供仅对目标目录生效的路径白名单，防止误删系统文件。")
    heading(doc, "2.2 功能需求", 2)
    add_table(doc, ["编号", "功能", "说明"], [
        ["F1", "目录/文件选择", "指定待擦除文件或目录，展示文件清单供确认"],
        ["F2", "多轮覆写擦除", "单遍随机、三遍 DoD 风格、可配置 N 遍；擦除后不可恢复"],
        ["F3", "进度与结果反馈", "实时进度、单文件成功/失败状态"],
        ["F4", "销毁证明生成", "记录文件名、大小、算法、遍数、时间戳、前后哈希；可导出 JSON/CSV"],
        ["F5", "审计日志", "记录操作者、时间、目标、操作类型、结果；可查可导出"],
        ["F6", "恢复对比实验", "普通删除 vs 安全擦除的恢复扫描对比（扩展）"],
        ["F7", "销毁证明校验", "哈希链完整性校验，检测记录篡改（扩展）"],
        ["F8", "敏感文件标记", "按扩展名/规则标记高风险文件（扩展）"],
    ])
    para(doc, "")
    heading(doc, "2.3 非功能需求", 2)
    add_table(doc, ["类别", "要求"], [
        ["安全性", "路径白名单限制；擦除前二次确认；禁止递归擦除根目录/系统目录"],
        ["可用性", "提示清晰、错误可理解；第三方 10 分钟内可按运行说明跑通"],
        ["性能", "单文件 ≥ 100 MB、目录 ≥ 1000 小文件；提供耗时统计"],
        ["可移植", "Windows 一键或脚本启动；依赖最少化"],
        ["可复现", "提供测试数据生成脚本、测试用例与实验步骤"],
    ])


def sec_threat(doc):
    heading(doc, "三、威胁与合规分析", 1)
    heading(doc, "3.1 威胁模型", 2)
    para(doc, "主要威胁为磁盘残留数据恢复：普通删除后文件内容驻留在未分配簇，"
              "使用文件雕刻（按魔数扫描）或专业恢复工具可还原原文，"
              "导致客户名单、合同、员工台账等敏感信息泄露。"
              "次要威胁包括：误擦除系统文件导致系统损坏；"
              "销毁记录被事后篡改导致无法举证；操作过程缺乏审计导致责任不清。")
    heading(doc, "3.2 合规要求与对策", 2)
    add_table(doc, ["合规要求", "本方案对策"], [
        ["不可恢复清除", "多轮覆写引擎：随机/固定模式覆写全部数据区后删除条目"],
        ["可核验销毁证据", "销毁证明哈希链（SHA-256），逐条衔接，支持篡改检测"],
        ["操作可追溯", "审计日志 JSONL 全量留痕（操作者/时间/目标/结果）"],
        ["防误删", "路径白名单 + 一次性确认令牌 + CLI 交互式二次确认"],
    ])


def sec_design(doc):
    heading(doc, "四、总体设计", 1)
    heading(doc, "4.1 系统架构", 2)
    para(doc, "系统采用四层架构：用户交互层（CLI + Vue Web 界面）→ 业务逻辑层"
              "（文件扫描、分类标记、擦除执行、销毁证明生成）→ 安全机制层"
              "（多轮覆写引擎、安全随机数、哈希链证明）→ 审计与存储层"
              "（操作审计日志、销毁记录库、报告导出）。")
    heading(doc, "4.2 模块划分", 2)
    add_table(doc, ["模块", "职责", "负责人"], [
        ["app/", "数据模型、白名单配置、业务编排、FastAPI 后端", "成员 A"],
        ["eraser/", "多轮覆写核心算法（single/dod3/random_n）", "成员 B"],
        ["proof/", "销毁证明、哈希链、导出与篡改校验", "成员 C"],
        ["audit/", "审计日志写入/查询/导出", "成员 C"],
        ["frontend/", "Vue 3 四面板界面（扫描/擦除/证明/审计）", "成员 D"],
        ["scripts/", "测试数据生成、恢复对比实验、性能实验、恢复工具", "成员 D"],
        ["tests/", "单元测试、功能测试、集成冒烟测试", "全员"],
    ])
    heading(doc, "4.3 技术选型", 2)
    add_table(doc, ["层次", "选型", "理由"], [
        ["语言", "Python 3.10+", "生态完善、离线可运行"],
        ["后端", "FastAPI + Pydantic", "接口自文档、类型校验"],
        ["前端", "Vue 3 + Vite", "轻量、组件化、开发快"],
        ["哈希/签名", "hashlib + cryptography", "标准库哈希；可选密钥签名"],
        ["存储", "JSON / JSONL", "零依赖、可读、易导出"],
        ["测试", "pytest + matplotlib", "自动化测试与实验图表"],
    ])
    heading(doc, "4.4 接口契约", 2)
    para(doc, "四人并行开发前由成员 A 发布接口契约 interfaces.md，冻结核心数据结构。"
              "擦除引擎返回 EraseResult（路径、算法、遍数、擦除前 SHA-256、耗时、成败），"
              "销毁证明生成 DestroyRecord（含时间戳、操作者、前序哈希、记录哈希），"
              "模块间以契约为唯一数据来源，保证独立开发与最终集成的一致性。")


def sec_mechanism(doc):
    heading(doc, "五、关键机制实现", 1)
    heading(doc, "5.1 多轮覆写擦除引擎", 2)
    para(doc, "覆写引擎实现三类算法：算法 A 单遍随机字节覆写；"
              "算法 B 三遍覆写（0x00 → 随机 → 0xFF，DoD 5220.22-M 风格）；"
              "算法 C 可配置 N 遍随机覆写。实现要点：")
    bullet(doc, "分块写入（默认 1 MB 块），避免大文件占用过多内存。")
    bullet(doc, "随机源采用 secrets.token_bytes / os.urandom，不使用伪随机 random 模块。")
    bullet(doc, "每遍覆写结束后执行 fh.flush() + os.fsync() 确保落盘。")
    bullet(doc, "全部覆写完成后删除文件条目；擦除前计算并记录 SHA-256 供证明使用。")
    bullet(doc, "异常封装进 EraseResult.error，不向调用方抛裸异常。")
    heading(doc, "5.2 销毁证明哈希链", 2)
    para(doc, "每个被擦除文件生成一条销毁记录，记录哈希按如下方式计算：")
    para(doc, "record_hash = SHA-256( canonical_json(payload) ‖ prev_hash )", bold=True, indent=False)
    para(doc, "其中 payload 为 EraseResult 字段与时间戳、操作者的规范化 JSON"
              "（键排序、紧凑分隔符）；首条记录 prev_hash 取 GENESIS，"
              "其后每条记录的 prev_hash 取上一条的 record_hash，形成哈希链。"
              "校验时逐条重算记录哈希并核对链衔接关系，任一处不匹配即判定篡改，"
              "并返回被篡改记录的下标位置。可选功能：使用本机密钥对对证明哈希签名。")
    heading(doc, "5.3 审计日志", 2)
    para(doc, "全部操作（扫描、擦除、校验、导出）写入审计日志，"
              "采用 JSONL 追加写（每行一条 JSON），记录时间戳、操作者、操作类型、"
              "目标路径、结果与详情；支持按类型/操作者过滤查询与 JSONL/CSV 导出。"
              "写入使用线程锁保证并发场景下日志完整。")
    heading(doc, "5.4 安全防护机制", 2)
    bullet(doc, "路径白名单：仅允许擦除 config.json 中 whitelist_roots 下的路径，"
                "系统目录列入拒绝列表，盘符根目录一律拒绝。")
    bullet(doc, "二次确认：扫描返回一次性 confirm_token 由服务端持有，"
                "擦除时按令牌取回服务端扫描清单并校验（令牌一次性、30 分钟过期），"
                "不信任客户端提交的路径；CLI 另有交互式 YES 确认。")
    bullet(doc, "开发与测试均在专用样本目录进行，杜绝误擦真实数据。")


def sec_system(doc):
    heading(doc, "六、系统实现与使用", 1)
    heading(doc, "6.1 命令行工具", 2)
    add_table(doc, ["命令", "功能"], [
        ["python main.py scan <path>", "扫描目标，显示文件清单与确认令牌"],
        ["python main.py erase <path> --algo dod3 --yes", "安全擦除（single/dod3/random_n）"],
        ["python main.py verify", "校验销毁证明哈希链"],
        ["python main.py export --format csv", "导出销毁记录报告"],
        ["python main.py audit", "查看/导出审计日志"],
        ["python main.py serve", "启动 FastAPI 后端"],
        ["python main.py init-samples", "生成测试样本数据"],
    ])
    heading(doc, "6.2 Web 界面", 2)
    para(doc, "前端为 Vue 3 单页应用，四步流程面板：① 扫描目标（文件清单、风险标记、"
              "确认令牌）→ ② 安全擦除（算法选择、二次确认弹窗、实时进度条、结果统计）"
              "→ ③ 销毁证明（记录列表、哈希链校验、JSON/CSV 导出）→ ④ 审计日志"
              "（过滤查询、导出）。后端为 FastAPI，提供扫描、异步擦除任务、进度轮询、"
              "记录与审计查询导出等 10 个 REST 接口。")
    heading(doc, "6.3 一键启动与恢复工具", 2)
    para(doc, "start.bat 一键启动前后端（自动检查依赖、生成样本、打开浏览器）。"
              "附带独立的文件雕刻恢复工具 scripts/recover.py（纯标准库实现），"
              "按文件魔数与特征串扫描磁盘镜像或原始卷，提取残留文件内容，"
              "用于恢复对抗演示；内置 demo 模式一键生成对比实验。")


def sec_test(doc):
    heading(doc, "七、测试与验证", 1)
    heading(doc, "7.1 功能测试", 2)
    para(doc, "采用 pytest 自动化测试，共 49 个用例全部通过（1 个签名用例因未安装"
              "cryptography 跳过），覆盖擦除引擎、销毁证明、审计日志、"
              "功能用例 T1–T5 与集成冒烟。")
    add_table(doc, ["用例", "场景", "结果"], [
        ["T1", "擦除单个小文本文件", "文件消失，销毁记录生成，哈希正确"],
        ["T2", "擦除混合类型目录（txt/jpg/docx/zip）", "全部处理成功，失败项有明确原因"],
        ["T3", "路径白名单外路径", "拒绝执行并提示（退出码 2 / HTTP 403）"],
        ["T4", "擦除前取消确认 / 令牌无效", "无任何文件被修改"],
        ["T5", "销毁证明校验与篡改检测", "未篡改通过；篡改后精确定位断链位置"],
    ])
    heading(doc, "7.2 恢复对抗测试（核心实验）", 2)
    para(doc, "构建模拟磁盘镜像，将同一组样本文件分别以普通删除（仅清索引）与"
              "三种安全擦除算法处理，再以字节级特征扫描检验内容残留：")
    add_table(doc, ["处理方式", "样本数", "可恢复数", "可恢复率", "特征命中"], [
        ["普通删除（仅清索引）", "11", "11", "100.0%", "72"],
        ["安全擦除 single ×1", "11", "0", "0.0%", "0"],
        ["安全擦除 dod3 ×3", "11", "0", "0.0%", "0"],
        ["安全擦除 random_n ×3", "11", "0", "0.0%", "0"],
    ])
    para(doc, "")
    chart = ROOT / "results" / "exp_recover" / "recover_chart.png"
    if chart.exists():
        add_picture(doc, chart, 12, "图 1  普通删除 vs 安全擦除：磁盘残留对比")
    para(doc, "结论：普通删除的文件内容可被完整恢复（特征串与文件结构均命中），"
              "安全擦除后三种算法均无法检出任何原始内容。")
    heading(doc, "7.3 性能测试", 2)
    add_table(doc, ["文件大小", "算法", "遍数", "耗时(ms)", "吞吐(MB/s)"], [
        ["1 MB", "single", "1", "8", "125.0"],
        ["1 MB", "dod3", "3", "13", "76.9"],
        ["10 MB", "single", "1", "23", "434.8"],
        ["10 MB", "dod3", "3", "42", "238.1"],
        ["100 MB", "single", "1", "179", "558.7"],
        ["100 MB", "dod3", "3", "350", "285.7"],
        ["100 MB", "random_n", "5", "551", "181.5"],
    ])
    para(doc, "")
    chart2 = ROOT / "results" / "exp_perf" / "perf_chart.png"
    if chart2.exists():
        add_picture(doc, chart2, 14, "图 2  擦除耗时与吞吐随文件大小变化")
    para(doc, "批量小文件：100 个 1 KB 文件总耗时 749 ms，1000 个 7415 ms，"
              "平均约 7.4 ms/个，瓶颈为每文件固定开销（SHA-256 计算与 fsync）。"
              "100 MB 文件三遍覆写耗时 350 ms，远优于任务书 5 秒门槛，满足性能需求。"
              "遍数成本近似线性，可按安全强度与时间成本权衡取 N。")


def sec_limits(doc):
    heading(doc, "八、适用条件与局限性", 1)
    bullet(doc, "HDD 场景：覆写擦除效果可靠，恢复对抗实验结论直接适用。")
    bullet(doc, "SSD/NVMe：受 wear-leveling 与 FTL 影响，逻辑层覆写不保证覆盖全部物理块，"
                "应配合 ATA Secure Erase / NVMe Format 或加密擦除（crypto-erase）。")
    bullet(doc, "快照与备份副本：卷影副本、文件系统快照、备份链中的副本不受覆写约束，"
                "需同步清理。")
    bullet(doc, "云存储与网络盘：客户端覆写无法触及服务端多副本，需依赖服务商销毁接口。")
    bullet(doc, "恢复实验的模拟盘验证算法语义与残留可观测性；真实磁盘结果"
                "与文件系统类型、TRIM 状态相关，复现时需注明环境。")


def sec_summary(doc):
    heading(doc, "九、总结", 1)
    para(doc, "本项目完成了面向敏感文件的安全擦除与销毁验证工具的设计与实现："
              "以多轮覆写引擎保证不可恢复清除，以 SHA-256 哈希链销毁证明提供可核验证据，"
              "以全量审计日志保证操作可追溯，并通过路径白名单与二次确认防止误擦除。"
              "功能、安全、性能三类测试验证了方案的有效性："
              "普通删除 100% 可恢复与安全擦除 0% 检出的对比实验构成核心证据链。"
              "后续可在加密擦除、硬件级安全擦除指令支持、签名验真 Web 化等方向扩展。")


def appendix(doc):
    page_break(doc)
    heading(doc, "附录 A  成员分工", 1)
    add_table(doc, ["成员", "角色", "负责模块", "主要贡献"], [
        ["成员 A", "架构与集成", "app/、main.py、接口契约", "接口约定、CLI/主流程、集成联调、报告"],
        ["成员 B", "擦除引擎", "eraser/", "三类覆写算法、fsync 落盘、单元测试"],
        ["成员 C", "证明与审计", "proof/、audit/", "哈希链、篡改检测、审计日志、导出"],
        ["成员 D", "测试与界面", "frontend/、scripts/、tests/", "Web 界面、实验脚本、功能测试、图表"],
    ])
    heading(doc, "附录 B  提交物清单", 1)
    add_table(doc, ["序号", "提交物", "位置"], [
        ["1", "源代码（含 README）", "仓库根目录"],
        ["2", "项目报告", "项目报告.docx"],
        ["3", "运行说明", "README.md"],
        ["4", "实验数据与图表", "results/"],
        ["5", "成员分工说明", "docs/任务指南_BCD.md"],
    ])


def main():
    doc = Document()
    setup(doc)
    cover(doc)
    abstract(doc)
    sec_background(doc)
    sec_requirements(doc)
    sec_threat(doc)
    sec_design(doc)
    sec_mechanism(doc)
    sec_system(doc)
    sec_test(doc)
    sec_limits(doc)
    sec_summary(doc)
    appendix(doc)
    doc.save(str(OUT))
    print(f"已生成: {OUT}")


if __name__ == "__main__":
    main()
