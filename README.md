# 《骷髅圣徒》Skelly Selest 简体中文补丁

适配 Steam 版 `v9.3` · 汉化：DragonRSTER

本仓库不包含任何游戏原始资源，仅对本地正版游戏文件进行备份与原地修补。

## 截图预览

![主菜单](screenshots/title.png)
![模式选择](screenshots/modes.png)
![容器选择](screenshots/vessels.png)

## 使用方法

需要 Windows + Python 3.10+。

1. 下载本仓库并解压（Code → Download ZIP）。
2. 双击 `安装汉化.bat`（自动安装依赖、识别 Steam 路径并备份原版文件）。
3. 通过 Steam 启动游戏。

命令行用法：`pip install -r requirements.txt` 后运行 `python apply_patch.py [游戏目录]`。

## 还原原版

双击 `还原原版.bat`，或在 Steam 中验证游戏文件完整性。

## 许可

补丁脚本与译文采用 [MIT License](LICENSE)；游戏原版权归原作者 **caiys** 所有，请支持正版。
