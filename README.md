# ForExam 0.1.0

双击 start.cmd 在 Windows 启动桌面版。当前机器的解释器为 `.venv\Scripts\python.exe`。双击 dev.cmd 进入开发终端，在项目根目录执行以下命令。

```bat
python -m forexam
python -m pytest -q
```

requirements.in 列出开发环境的直接依赖，requirements.lock 记录本机 Python 3.12 的完整版本。更换环境位置时同步调整两个启动脚本。

## 使用范围

- 首页和知识库可新建课程。运行状态通过后台线程读取本机 Ollama 模型列表。未连接时仅检查本地模型清单，不会自动启动服务、下载模型或调用推理。
- 设置支持 HTTPS 地址、模型名和密钥的环境变量名。不要在任何字段粘贴密钥。已配置仅表示变量有值，未验证访问权限和模型名称。当前没有云端请求。
- 默认数据库为 data/forexam.sqlite3。切换到空目录会创建独立库，切回原目录即可恢复原课程。退出应用后备份该数据库文件即可。窗口、主题和路径保存在 .local/settings.json。日志为 .local/forexam.log。
- 导入与主题管理计划在 V0.2 实现，向量索引与清理在 V0.3，问答在 V0.4，练习与考试在 V0.6 至 V0.7。当前这些入口仅显示计划。

## 代码组织

- forexam/__main__.py 管理进程锁、日志和 Qt 生命周期。
- forexam/ui 包含窗口导航、页面、控件、主题、矢量图和后台任务适配器。
- forexam/services 负责环境检测。后续将文档、检索和模型调用分别放在独立服务下。
- forexam/storage 管理配置原子写入及 SQLite 事务。以 PRAGMA user_version 标识结构版本，后续增加迁移脚本。
- tests 使用独立临时目录测试，避免读写实际课程库。

界面通过服务或存储接口获取数据。长耗时操作移出 Qt 主线程，后台结果通过信号更新界面。运行数据、日志、测试截图与密钥文件不纳入版本控制。

