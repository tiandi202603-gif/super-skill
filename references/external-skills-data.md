# 数据分析、指标与增长

常见线索包括SQL、留存、实验、仪表盘、埋点、SEO、新用户引导。热度与核验方法见[清单入口](external-skills.md)。

| 场景 | 候选 Skill | 适用条件 |
| --- | --- | --- |
| 按人群或起始时间观察留存 | **cohort-analysis** · `phuryn/pm-skills` | 有授权的业务事件，需定义起始事件、分群、观察窗口与粒度；先复核日期口径和缺失数据。 [官方 Skill](https://github.com/phuryn/pm-skills/blob/main/pm-data-analytics/skills/cohort-analysis/SKILL.md) · [MIT](https://github.com/phuryn/pm-skills/blob/main/LICENSE) |
| 读取对照实验结果 | **ab-test-analysis** · `phuryn/pm-skills` | 已有分组、样本和结果数据时检查结论稳定性；报告效应、限制及数据口径。 [官方 Skill](https://github.com/phuryn/pm-skills/blob/main/pm-data-analytics/skills/ab-test-analysis/SKILL.md) · [MIT](https://github.com/phuryn/pm-skills/blob/main/LICENSE) |
| 从业务口径得到可复核 SQL | **sql-queries** · `phuryn/pm-skills` | 有获准的字段、表结构和数据库方言，需要把指标转成可审查查询时使用；实际运行限于当前授权与项目数据边界。 [官方 Skill](https://github.com/phuryn/pm-skills/blob/main/pm-data-analytics/skills/sql-queries/SKILL.md) · [MIT](https://github.com/phuryn/pm-skills/blob/main/LICENSE) |
| 仪表盘指标组织 | **metrics-dashboard** · `phuryn/pm-skills` | 需要从目标和指标定义设计仪表盘分层与核对标准时采用；项目、时间和指标口径重新核实。 [官方 Skill](https://github.com/phuryn/pm-skills/blob/main/pm-product-discovery/skills/metrics-dashboard/SKILL.md) · [MIT](https://github.com/phuryn/pm-skills/blob/main/LICENSE) |
| 核心指标及输入指标 | **north-star-metric** · `phuryn/pm-skills` | 组织已有战略问题，需解释用户价值如何连到可跟踪的指标时采用；核实实际能采的数据。 [官方 Skill](https://github.com/phuryn/pm-skills/blob/main/pm-marketing-growth/skills/north-star-metric/SKILL.md) · [MIT](https://github.com/phuryn/pm-skills/blob/main/LICENSE) |
| 分析事件缺失或重复 | **analytics** · `coreyhaines31/marketingskills` | 事件命名、属性和验证反复出错时考虑；按同意机制及数据范围规划工具接入。 [官方 Skill](https://github.com/coreyhaines31/marketingskills/blob/main/skills/analytics/SKILL.md) · [MIT](https://github.com/coreyhaines31/marketingskills/blob/main/LICENSE) |
| 转化事件和归因核对 | **conversion-tracking** · `coreyhaines31/marketingskills` | 页面转化报表跨平台不一致时检查定义、漏报和重复；需明确哪些账户和数据获准使用。 [官方 Skill](https://github.com/coreyhaines31/marketingskills/blob/main/skills/conversion-tracking/SKILL.md) · [MIT](https://github.com/coreyhaines31/marketingskills/blob/main/LICENSE) |
| 网页索引与技术 SEO 走查 | **seo-audit** · `coreyhaines31/marketingskills` | 有授权页面及具体索引或元数据疑点时采用；站点工具与数据按授权范围配置。 [官方 Skill](https://github.com/coreyhaines31/marketingskills/blob/main/skills/seo-audit/SKILL.md) · [MIT](https://github.com/coreyhaines31/marketingskills/blob/main/LICENSE) |
| 新用户引导掉点 | **onboarding** · `coreyhaines31/marketingskills` | 已有产品路径、激活定义或行为数据，缺少引导优化实验方案时使用。 [官方 Skill](https://github.com/coreyhaines31/marketingskills/blob/main/skills/onboarding/SKILL.md) · [MIT](https://github.com/coreyhaines31/marketingskills/blob/main/LICENSE) |
| 内容主题反复重排 | **content-strategy** · `coreyhaines31/marketingskills` | 需要围绕目标对象、问题和现有内容做运营优先级时考虑；素材质量需另验。 [官方 Skill](https://github.com/coreyhaines31/marketingskills/blob/main/skills/content-strategy/SKILL.md) · [MIT](https://github.com/coreyhaines31/marketingskills/blob/main/LICENSE) |
