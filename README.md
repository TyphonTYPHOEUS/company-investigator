# 企业调查员

**Company Investigator** 是一项面向中文企业研究的 Agent Skill。给出公司名、官网、品牌、注册号、证券代码、名片或介绍册，Agent 就会核对主体，追查业务、财务和风险，把结论与可打开的原始出处整理在一起。

[下载安装包](https://github.com/TyphonTYPHOEUS/company-investigator/releases/latest) · [技能入口](SKILL.md) · [安装与自测](references/acceptance.md) · [MIT 许可证](LICENSE)

## 快速开始

1. 在 [Releases](https://github.com/TyphonTYPHOEUS/company-investigator/releases) 下载 `company-investigator.zip`。支持 ZIP 导入的平台可直接导入。
2. 手动安装时解压一次，将完整的 `company-investigator` 文件夹放进目标 Agent 的技能目录。确认 `SKILL.md` 位于该文件夹第一层，并保留 `agents/`、`assets/`、`references/`、`scripts/`。
3. 刷新技能列表或新开会话。直接输入企业名称或官网。需要显式调用时使用 `$company-investigator`。

使用 Git 安装时，在目标 Agent 的技能目录内执行以下命令。它会创建名为 `company-investigator` 的目录。

```bash
git clone --depth 1 https://github.com/TyphonTYPHOEUS/company-investigator.git
```

## 怎样提问

| 需要了解什么 | 可以这样说 |
|---|---|
| 完整背调 | 直接发送企业官网，或输入“帮我调查这家公司，整理公开资料和原件。” |
| 交易前核验 | “这份介绍册声称服务过三家上市公司，哪些有买方披露或金额可以核对？” |
| 财务变化 | “查这家公司过去三年的收入和现金流，遇到更正公告请把前后数字并列。” |
| 采购风险 | “核对这项招标最后由谁中标，后面是否更正、签约或验收？” |
| 效果验证 | “核查这份 GEO 案例的样本、分母和前后变化，区分展示数据与实际订单。” |

只问单项时聚焦回答，并列出关键出处和证据边界。仅提供企业线索时默认做完整调查。若同名歧义会改变判断，Agent 会先核对候选主体，必要时再请你补一条线索。

## 交付内容

| 文件 | 可以核对什么 |
|---|---|
| [00_调查报告.md](assets/report.md) | 主体匹配、重要事实、经营模式、关键风险与可能改变判断的新证据 |
| [企业信用体检单.md](assets/credit.md) | 登记、股权变更、异常、司法程序、处罚及可核实的最新状态 |
| [覆盖与缺口.md](assets/coverage.md) | 地区、时段、检索名称、已查范围和未取得的资料 |
| `证据索引.md` | 发布者、原文、披露和查询日期、页码或行号、来源关系及证明范围 |
| `资料总目录与校验.md` | 文件路径、字节数、SHA-256 和原件链接 |
| 专题目录及原件 | 在允许保存的范围内保留 PDF、表格、图片、视频等原格式文件 |

默认直接交付报告和资料文件。只有明确要求压缩企业资料时才生成调查 ZIP。

**举个虚构的例子。** 某公司宣传“提及率增长 100%”。同一批问题，前期 10 次中有 3 次提及，后期 10 次中有 6 次。提及率由 30% 升至 60%，增加 30 个百分点，相对增长 100%。如果原表注明为演示样例，报告会保留这项复算，并说明它无法证明真实客户获得了询盘或订单。

## 运行条件与自测

- 目标 Agent 负责搜索、阅读、交叉核对和撰写。实际覆盖受可用网络、文档解析和数据访问权限影响。没有联网能力时，只分析提供的材料并注明未实时核验。
- 本地脚本使用 Python 3.9 及以上版本，支持建档、编目、校验和按需压缩。可选的 `pypdf` 可自动读取 PDF 总页数。无法运行脚本时可按[手工交付流程](references/delivery.md)完成相应步骤。
- 在技能根目录运行离线自测。测试在临时目录生成虚构材料，检查断链、错引、哈希、页码和 ZIP 还原，结束后清理。

```bash
python3 -B scripts/selftest.py
python3 -B scripts/rates.py change 3 10 6 10
```

## 方法与使用边界

按需查看[主体识别与跨地区检索](references/research.md)、[信用核查](references/credit.md)、[中国官方资料](references/china.md)、[商业分析与复算](references/analysis.md)和[官网案例核查](references/casework.md)。

只处理公开合规资料及获授权的输入。不绕过访问限制，不把未能访问写成查无记录。请将实际调查文件放在仓库外，提交反馈时移除个人信息、机密资料和访问凭证。文件校验可以发现内容变动，事实是否成立仍需核读原文。

## 许可与致谢

项目采用 [MIT 许可证](LICENSE)。整合的四项上游方法保留各自的[版权及许可声明](references/notices.md)。本项目的许可范围不包括调查中取得的第三方文档、商标或图片。
