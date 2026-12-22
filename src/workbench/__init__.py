from workbench import testmode

testmode.install()  # 放在包入口：网页服务、MCP、命令行工具都先过这里；没设 WORKBENCH_TEST_DIR 就什么都不做
