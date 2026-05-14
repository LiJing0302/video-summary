import Link from "next/link";
import { createCollectionAction, createImportAction, runQueueAction } from "./server-actions";
import { getCollections, getProjects } from "@/lib/server-data";

export default async function HomePage() {
  const [projects, collections] = await Promise.all([getProjects(), getCollections()]);

  return (
    <main className="site-shell">
      <section className="hero">
        <div className="hero-card">
          <p className="eyebrow">Subtitle Review Workspace</p>
          <h1>先把字幕生成和时间对齐单独调顺</h1>
          <p>
            当前版本先收敛到最小可调试闭环：导入视频、抽取字幕、在前端逐段查看字幕和对应时间。字幕校正、结构化总结、
            主题归纳等 AI 后处理能力已经暂时关闭，方便聚焦 OCR 识别质量和时间轴映射。
          </p>
          <div className="hero-points">
            <div className="hero-point">
              <strong>只保留字幕主链路</strong>
              <span>worker 处理到字幕产出即完成，不再继续做 LLM 校正和分析，减少干扰项。</span>
            </div>
            <div className="hero-point">
              <strong>前端直接查看时间轴</strong>
              <span>项目详情页现在是纯视频加字幕联动界面，适合逐段检查字幕内容和时间点是否贴合。</span>
            </div>
            <div className="hero-point">
              <strong>为后续修复留接口</strong>
              <span>数据文件和 API 还保留原来的输出位置，后面把 OCR 和时间校正优化好后，再逐步接回 AI 能力。</span>
            </div>
          </div>
        </div>

        <div className="sidebar-card">
          <div>
            <p className="eyebrow">快速导入</p>
            <h2>创建项目与合集</h2>
            <p>表单会把项目写入本地 `app_data`，并生成待处理 job。只要 worker 容器在运行，就会自动消费队列并生成字幕和时间轴结果。</p>
          </div>

          <form action={createImportAction}>
            <input name="title" placeholder="项目标题，例如：AI 语音日记本演示" />
            <input name="sourceUrl" placeholder="视频链接，例如：https://www.bilibili.com/video/..." required />
            <button className="primary-button" type="submit">
              创建链接项目
            </button>
          </form>

          <form action={createCollectionAction}>
            <input name="title" placeholder="合集标题，例如：语音 AI 案例库" required />
            <input name="description" placeholder="合集描述（可选）" />
            <button className="secondary-button" type="submit">
              新建合集
            </button>
          </form>

          <form action={runQueueAction}>
            <button className="secondary-button" type="submit">
              刷新队列状态
            </button>
          </form>
        </div>
      </section>

      <section>
        <div className="section-heading">
          <div>
            <p className="eyebrow">Projects</p>
            <h2>项目列表</h2>
          </div>
        </div>
        <div className="grid projects-grid">
          {projects.map((project) => (
            <Link key={project.id} href={`/projects/${project.id}`} className="listing-card">
              <p className="eyebrow">{project.sourceType}</p>
              <h3>{project.title}</h3>
              <p>
                状态：{project.status}，字幕来源 {project.metrics.transcriptSource}，字幕段落 {project.metrics.segmentCount}
              </p>
              <div className="card-meta">
                <span>{project.language}</span>
                <span>{Math.round(project.durationMs / 1000)} 秒</span>
              </div>
            </Link>
          ))}
        </div>
      </section>

      <section>
        <div className="section-heading">
          <div>
            <p className="eyebrow">Collections</p>
            <h2>合集列表</h2>
          </div>
        </div>
        <div className="grid projects-grid">
          {collections.map((collection) => (
            <Link key={collection.id} href={`/collections/${collection.id}`} className="collection-card">
              <p className="eyebrow">collection</p>
              <h3>{collection.title}</h3>
              <p>{collection.description || "用于跨项目归纳共性主题、差异点与代表金句。"}</p>
              <div className="card-meta">
                <span>{collection.projectIds.length} 个项目</span>
              </div>
            </Link>
          ))}
        </div>
      </section>
    </main>
  );
}
