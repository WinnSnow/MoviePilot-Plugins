# TMDB 单集补图 · MoviePilot v2

为 MP **本地存储**里的电视剧补缺失的单集剧照。保留 MP 自带刮削，不接管转移、不改视频或 NFO、不覆盖已有图片。可选通知 Jellyfin 刷新对应视频。

## 安装

适用 MP v2.12.0 起的 v2 版本，按 v2.15.6 接口核对。使用 MP 自带的 requests、Pillow，无需另装依赖。

### 插件市场（推荐）

在 MP 的插件市场设置中添加以下仓库，若已添加则直接刷新市场：

```text
https://github.com/WinnSnow/MoviePilot-Plugins
```

搜索 **TMDB 单集补图**（作者 **WinnSnow**），安装后选择 MP 已启用的 Jellyfin 服务器。此插件与「企微可信IP守护」共用市场地址，独立安装和配置。

### 本地仓库

1. 将 ZIP 解压到 MP 配置卷下的一个新目录，例如容器内的 `/config/local-plugins/episodestillfill`。确认该目录**直接包含** `package.v2.json` 和 `plugins.v2/`。也可把本仓库目录只读挂载到该位置。
2. 给 MP 设置环境变量 `PLUGIN_LOCAL_REPO_PATHS=/config/local-plugins/episodestillfill`。若已有本地仓库，用英文逗号追加路径。Docker Compose 修改环境变量后用 `docker compose up -d` 使之生效。
3. 打开 MP 插件市场，刷新并搜索 **TMDB 单集补图**，安装。服务器下拉框来自 MP 已启用的 Jellyfin 配置。插件不另外保存密钥。

## 先验证《示例剧》S01E173

1. 启用插件，保持 **仅预览**，补图范围只填这一行（使用 MP 容器内的实际视频路径）：

   ```text
   /library/电视剧/示例剧 (2023)/Season 1/示例剧 - S01E173 - 第 173 集.mkv
   ```

2. 选择 Jellyfin 服务器。两个容器中的媒体库路径相同则映射留空。若 MP 中的 `/library/电视剧` 对应 Jellyfin 中的 `/media/电视剧`，填 `/library => /media`。一行一条，最长目录前缀优先，未匹配则使用原路径。
3. 保存，在 MP 的定时任务中手动执行 **单集补图 · 目录补漏**。插件日志会显示命中单集主图、命中图片列表、暂无剧照或跳过原因。预览只查地址，不下载图片，不通知 Jellyfin。
4. 确认日志中的路径后关闭 **仅预览**，保存并再运行一次。成功后会在视频旁看到 `示例剧 - S01E173 - 第 173 集.jpg`。详情页显示本次 MP 启动后最近一批的补图和通知计数。
5. 将范围改为 `/library/电视剧/示例剧 (2023)` 或希望维护的剧集目录（每行一个），开启 **入库后延迟复查**。单文件范围不会自动扩展到其他集。

## 工作方式

- **新入库**：接收 `TransferComplete` 和 `MetadataScrape`，按目标路径合并，最后一次事件 120 秒后进入复查，每分钟处理到期任务。两个事件都不是刮削完成通知，故实际写入前还会再次检查图片。未处理的内存事件在重启或重配后由目录补漏兜底。
- **历史缺图**：默认每 12 小时递归检查指定目录，可手动运行。仅处理 MP 允许的视频扩展名；不跟随子目录软链接，视频软链接在链接旁写图。MP 容器需要能读媒体目录并在其中创建文件。未挂载到本地的网盘不在扫描范围内。
- **识别**：优先核对视频同名 NFO 的季集号和文件名 `S01E173`，支持 `S00` 特别篇。剧 ID 来自当前目录或上一层的 `tvshow.nfo` 顶层 `tmdbid` / `uniqueid type="tmdb"`，入库时也可使用事件的剧 ID。单集 NFO 里的 TMDB ID 是**单集 ID**，不拿它查询整剧。有单集 ID 就必须匹配；冲突和合并集跳过。
- **剧集组**：只按 TMDB 标准季集号查询，不自动转换剧集组编号。插件会记住入库事件中标明使用剧集组的季目录。历史库若使用剧集组，请开启 **必须核对单集 ID**，缺少单集 ID 时也跳过，避免补错。
- **查图**：复用 MP 的 TMDB API 域名、密钥、代理和图片域名。先取单集详情的 `still_path`，为空再查该集 `/images`，不按语言过滤，优先选宽度最大的有效剧照。两者都没有时不拿其他集的图替代，留待下轮再查。遇到 HTTP 401、403、429 停止本批。
- **落盘**：已有同名或 `-thumb` 的 JPG/JPEG、PNG、WebP、AVIF 均跳过（含 Jellyfin 的 `metadata/` 子目录），也不替换零字节占位文件。图片解码验证后独占创建同名 JPG。新文件删除即可撤销本次补图，停用插件不会删除已下载的图。
- **Jellyfin**：只报告实际补图成功的视频路径，以及此前失败的通知。按服务持久化失败路径，下次非预览任务重试，无需重新下图。接口是 `POST /Library/Media/Updated`，每批最多 50 条，不触发全库刷新。**已受理**表示 Jellyfin 收到了通知，不代表界面已刷新；若仍无图，核对映射和 Jellyfin 是否能读到 JPG。

## 为什么 NFO 已保存仍没图？

MP v2.15.6 的 [TMDB 刮削器](https://github.com/jxxghp/MoviePilot/blob/1528176beacc0f9f8d8d9cbf1adf048b0da67b5c/app/modules/themoviedb/scraper.py#L98-L118) 从整季或剧集组数据中找这一集的 `still_path`。[图片处理流程](https://github.com/jxxghp/MoviePilot/blob/1528176beacc0f9f8d8d9cbf1adf048b0da67b5c/app/chain/media.py#L1223-L1235) 在没有图片地址时就返回，尚未尝试下载。单凭该日志不能区分缓存、数据源、季集映射或当时 TMDB 尚未更新。插件改查 [单集详情](https://developer.themoviedb.org/reference/tv-episode-details) 和 [单集图片列表](https://developer.themoviedb.org/reference/tv-episode-images)。

## 离线测试

Python 3.11+、requests、Pillow；在仓库根目录运行 `python3 -B -m unittest discover -s tests_episodestillfill -v`。测试使用模拟接口、临时媒体目录和实际 JPEG 编解码，不连接用户的 MP、TMDB 或 Jellyfin。
