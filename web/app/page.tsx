import Link from "next/link";
import { createCollectionAction, createImportAction, createUploadAction } from "./server-actions";
import { getCollections, getProjects } from "@/lib/server-data";

export default async function HomePage() {
  const [projects, collections] = await Promise.all([getProjects(), getCollections()]);
  const recentProjects = projects.slice(0, 4);
  const recentCollections = collections.slice(0, 3);

  return (
    <main className="home-workbench">
      <aside className="home-sidebar">
        <div className="home-brand">
          <div className="brand-badge">VC</div>
          <button className="sidebar-fold" type="button" aria-label="折叠侧栏">
            ⫶
          </button>
        </div>

        <nav className="home-nav" aria-label="首页导航">
          <a className="home-nav-item is-active" href="#create">
            <span>✦</span>
            新项目
          </a>
          <a className="home-nav-item" href="#projects">
            <span>▤</span>
            项目库 ({projects.length})
          </a>
          <a className="home-nav-item" href="#collections">
            <span>□</span>
            合集 ({collections.length})
          </a>
        </nav>

        <div className="home-sidebar-section">
          <p>合集</p>
          <form action={createCollectionAction} className="mini-collection-form">
            <input name="title" placeholder="新合集名称" required />
            <input name="description" placeholder="描述（可选）" />
            <button type="submit">新建合集</button>
          </form>
        </div>

        <div className="home-sidebar-section is-muted">
          <p>最近项目</p>
          {recentProjects.length > 0 ? (
            <div className="home-sidebar-list">
              {recentProjects.map((project) => (
                <Link key={project.id} href={`/projects/${project.id}`}>
                  {project.title}
                </Link>
              ))}
            </div>
          ) : (
            <span>暂无项目，先粘贴一个视频链接。</span>
          )}
        </div>

        <div className="home-sidebar-foot">
          <strong>字幕解析工作台</strong>
          <span>导入视频后，worker 会生成 raw.srt 和可检查的字幕时间轴。</span>
        </div>
      </aside>

      <section className="home-canvas">
        <header className="home-topline">欢迎使用视频字幕解析工具</header>

        <section className="home-hero" id="create">
          <div className="home-title-lockup">
            <h1>
              <span>VideoCopy</span> 让音视频字幕解析更快，更好检查
            </h1>
            <p>当前版本聚焦“视频导入 → 字幕生成 → 时间轴校验”，暂不展示未接入的 AI 总结和内容分析入口。</p>
          </div>

          <div className="import-console">
            <div className="import-tabs" aria-label="导入方式">
              <span className="import-tab is-active">🔗 链接</span>
              <span className="import-tab">⬆ 上传</span>
            </div>

            <div className="import-panel">
              <form action={createImportAction} className="link-import-form">
                <input name="title" placeholder="项目标题（可选）" />
                <textarea
                  name="sourceUrl"
                  placeholder="请输入音视频链接，支持 Bilibili / 小红书 / 抖音 / YouTube 等已接入来源"
                  required
                />
                <div className="import-actions">
                  <span>生成后进入项目页检查字幕和时间轴</span>
                  <button type="submit">创建字幕项目</button>
                </div>
              </form>
            </div>

            <form action={createUploadAction} className="upload-strip">
              <input name="title" placeholder="上传项目标题（可选）" />
              <label>
                <input name="file" type="file" accept="video/*" required />
                选择本地视频
              </label>
              <button type="submit">上传并解析</button>
            </form>
          </div>

          <div className="quick-hints">
            <span>快速体验：</span>
            <span>粘贴链接创建项目</span>
            <span>上传本地视频</span>
            <span>在项目页逐段校验字幕</span>
          </div>
        </section>

        <section className="home-dock" aria-label="项目和合集">
          <div className="home-dock-column" id="projects">
            <div className="home-dock-header">
              <span>项目库</span>
              <small>{projects.length} 个项目</small>
            </div>
            <div className="home-card-list">
              {projects.length > 0 ? (
                projects.map((project) => (
                  <Link key={project.id} href={`/projects/${project.id}`} className="home-data-card">
                    <strong>{project.title}</strong>
                    <span>
                      {project.sourceType} · {project.status} · {project.metrics.segmentCount} 段字幕
                    </span>
                  </Link>
                ))
              ) : (
                <div className="home-empty-card">暂无项目，先从上方创建一个字幕解析任务。</div>
              )}
            </div>
          </div>

          <div className="home-dock-column" id="collections">
            <div className="home-dock-header">
              <span>合集</span>
              <small>{collections.length} 个合集</small>
            </div>
            <div className="home-card-list">
              {recentCollections.length > 0 ? (
                recentCollections.map((collection) => (
                  <Link key={collection.id} href={`/collections/${collection.id}`} className="home-data-card">
                    <strong>{collection.title}</strong>
                    <span>{collection.description || `${collection.projectIds.length} 个项目`}</span>
                  </Link>
                ))
              ) : (
                <div className="home-empty-card">暂无合集，可在左侧创建。</div>
              )}
            </div>
          </div>
        </section>
      </section>
    </main>
  );
}
