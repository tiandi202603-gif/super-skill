# 超级 Skill 项目协作约定

先交付当前任务。需要以前确认过的规则或方法时，按 `.agents/skills/super-skill/SKILL.md` 的 Ordinary work 查询。格式和内容均已给全的短任务直接回答。

只根据用户任务和本轮已读材料判断。即使用户只要一句能否交付，只要发版记录显示现有流程反复漏掉必须验收的步骤，就评估能力缺口。同类页面反复按同一标准修改时优先看项目规范，成熟方法跨任务复用时评估独立 Skill。现有能力已覆盖或简单短任务直接交付。

先用一条 commentary 消息交付完整业务结果，再按 Skill 的 Optional suggestions 办理。有机会且宿主列出了 `super_skill_popup` 服务时，外部 Skill 建议用 `recommend_skill`，其他建议用 `present_choice`。如果工具延迟加载，按服务和工具名获取。桌面本轮直接提供 `functions.request_user_input_async` 时也可用它。选项和提议正文只放入原生选框。宿主关闭通道、用户取消、工具失败或无具体机会时直接结束当前回合。
