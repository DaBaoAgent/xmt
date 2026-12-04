# tools/legacy

历史一次性脚本归档，**不再维护、不要在这里加新脚本**。

这里放的是早期逐条出稿、逐条修补时写的 `fix_*` / `make_*` / `update_*` / `rewrite_*`
脚本，每一份都对应某一批具体稿件的补丁，任务完成后已无复用价值。

现行出稿方式：

- 拍摄脚本（含对标模式）：`python -m scriptgen add "<链接>"`
- 展厅分镜出稿（无对标模式）：`python tools/make_showroom_scripts.py`
- 稿件质检：`python tools/check_dialogue_quality.py`
- 归档：`python tools/archive_scripts.py`

需要复现某批历史稿件的修补逻辑时，按文件名里的编号去 `git log` 找对应提交。
