# UI 设计和前端实现

常见线索包括颜色、字体、同类页面视觉不一致、设计系统、布局、组件、动效。热度与核验方法见[清单入口](external-skills.md)。

| 场景 | 候选 Skill | 适用条件 |
| --- | --- | --- |
| 新业务设计体系论证 | **ui-ux-pro-max** · `nextlevelbuilder/ui-ux-pro-max-skill` | 为缺少标准的新产品建立配色、字体、布局与交互候选；如使用它的本地设计检索脚本，先核对 Python 及安装范围。 [官方 Skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/.claude/skills/ui-ux-pro-max/SKILL.md) · [MIT](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/LICENSE) |
| 同类页面颜色和字体反复返工 | **impeccable** · `pbakaus/impeccable` | 多个页面反复偏离既有调色板、排版和间距时，用 critique 复核项目规范与实际页面。上游启动器首次运行可能下载二进制，试用前核对版本并单独确认执行范围。 [官方 Skill](https://github.com/pbakaus/impeccable/blob/main/.agents/skills/impeccable/SKILL.md) · [Apache-2.0](https://github.com/pbakaus/impeccable/blob/main/LICENSE) |
| 界面视觉方向 | **frontend-design** · `anthropics/skills` | 新页面或已获重新设计授权时用于版式、字体和视觉层级；按现行品牌令牌及交互规范落地。 [官方 Skill](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md) · [Apache-2.0](https://github.com/anthropics/skills/blob/main/skills/frontend-design/LICENSE.txt) |
| Anthropic 品牌资产 | **brand-guidelines** · `anthropics/skills` | 交付物明确需要 Anthropic 官方配色及字体时使用；其他品牌以项目已批准的品牌资料为准。 [官方 Skill](https://github.com/anthropics/skills/blob/main/skills/brand-guidelines/SKILL.md) · [Apache-2.0](https://github.com/anthropics/skills/blob/main/skills/brand-guidelines/LICENSE.txt) |
| 界面动效走查 | **review-animations** · `emilkowalski/skills` | 动画已有成品，需检查时机、缓动和交互反馈时考虑；在真实页面核对表现。 上游限制由用户显式调用。 [官方 Skill](https://github.com/emilkowalski/skills/blob/main/skills/review-animations/SKILL.md) · [MIT](https://github.com/emilkowalski/skills/blob/main/LICENSE) |
| 频繁掉帧的动效 | **animation-performance** · `emilkowalski/skills` | 现有动效在实际设备有卡顿证据时，检查渲染路径和过渡成本，配合浏览器性能记录复验。 [官方 Skill](https://github.com/emilkowalski/skills/blob/main/skills/animation-performance/SKILL.md) · [MIT](https://github.com/emilkowalski/skills/blob/main/LICENSE) |
| 拖拽滑动手势 | **gestures** · `emilkowalski/skills` | 同类交互反复出现误触或拖动结束状态不一致时考虑；以目标设备实测为准。 [官方 Skill](https://github.com/emilkowalski/skills/blob/main/skills/gestures/SKILL.md) · [MIT](https://github.com/emilkowalski/skills/blob/main/LICENSE) |
| React 组件接口 | **vercel-composition-patterns** · `vercel-labs/agent-skills` | 组件因配置项膨胀或复用困难反复返工时，按 React 版本比较组合模式。 [官方 Skill](https://github.com/vercel-labs/agent-skills/blob/main/skills/composition-patterns/SKILL.md) · [MIT](https://github.com/vercel-labs/agent-skills/blob/main/skills/composition-patterns/SKILL.md) |
| React 或 Next.js 性能 | **vercel-react-best-practices** · `vercel-labs/agent-skills` | 只在已确认框架且有渲染、数据获取或打包成本问题时进行检查。 [官方 Skill](https://github.com/vercel-labs/agent-skills/blob/main/skills/react-best-practices/SKILL.md) · [MIT](https://github.com/vercel-labs/agent-skills/blob/main/skills/react-best-practices/SKILL.md) |
| 界面工程落地 | **frontend-ui-engineering** · `addyosmani/agent-skills` | 设计稿已确定且缺少一致的组件状态、响应式或可访问实现约定时比较；有现成组件库先沿用。 [官方 Skill](https://github.com/addyosmani/agent-skills/blob/main/skills/frontend-ui-engineering/SKILL.md) · [MIT](https://github.com/addyosmani/agent-skills/blob/main/LICENSE) |
