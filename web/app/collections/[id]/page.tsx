import Link from "next/link";
import { notFound } from "next/navigation";
import { getCollectionViewModel } from "@/lib/server-data";

export default async function CollectionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const viewModel = await getCollectionViewModel(id);
  if (!viewModel) {
    notFound();
  }

  return (
    <main className="site-shell">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Collection</p>
          <h2>{viewModel.collection.title}</h2>
        </div>
        <Link href="/" className="secondary-button">
          返回首页
        </Link>
      </div>

      <section className="collection-layout">
        <div className="hero-card">
          <p className="eyebrow">合集总摘要</p>
          <h3>{viewModel.collection.description || "跨项目主题归纳"}</h3>
          <p>{viewModel.overview}</p>
          <div className="tag-row">
            {viewModel.collection.projectIds.map((projectId) => (
              <span key={projectId}>{projectId}</span>
            ))}
          </div>
        </div>

        <div className="grid projects-grid">
          <div className="sidebar-card">
            <h3>共性主题</h3>
            {viewModel.commonThemes.map((theme) => (
              <div key={theme.label} className="info-card">
                <strong>{theme.label}</strong>
                <p>{theme.summary}</p>
                <div className="keyword-row">
                  {theme.keywords.map((keyword) => (
                    <span key={keyword}>{keyword}</span>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <div className="sidebar-card">
            <h3>项目对比</h3>
            {viewModel.projectComparisons.map((project) => (
              <Link key={project.projectId} href={`/projects/${project.projectId}`} className="linked-card">
                <div className="card-header">
                  <strong>{project.title}</strong>
                  <span>{project.projectId}</span>
                </div>
                <p>{project.overview}</p>
                <div className="keyword-row">
                  {project.tags.map((tag) => (
                    <span key={tag}>{tag}</span>
                  ))}
                </div>
              </Link>
            ))}
          </div>
        </div>

        <div className="sidebar-card">
          <h3>跨项目时间线</h3>
          {viewModel.crossProjectTimeline.map((item) => (
            <Link key={`${item.projectId}-${item.chapterTitle}`} href={`/projects/${item.projectId}`} className="linked-card">
              <div className="card-header">
                <strong>{item.chapterTitle}</strong>
                <span>{item.title}</span>
              </div>
              <p>{item.summary}</p>
            </Link>
          ))}
        </div>
      </section>
    </main>
  );
}
