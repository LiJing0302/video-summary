import Link from "next/link";
import { notFound } from "next/navigation";
import { ProjectPlayer } from "@/components/project-player";
import { getProject, getProjectViewModel } from "@/lib/server-data";

export default async function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [project, viewModel] = await Promise.all([getProject(id), getProjectViewModel(id)]);
  if (!project) {
    notFound();
  }

  if (!viewModel) {
    return (
      <main className="site-shell">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Project Detail</p>
            <h2>{project.title}</h2>
          </div>
          <Link href="/" className="secondary-button">
            返回首页
          </Link>
        </div>
        <section className="empty-card">
          <h3>{project.status === "failed" ? "项目处理失败" : "项目还在处理中"}</h3>
          {project.status === "failed" ? (
            <p>
              当前项目状态为 <strong>{project.status}</strong>。
              {project.error ? ` 失败原因：${project.error}` : " 请检查 worker 日志。"}
            </p>
          ) : (
            <p>
              当前项目状态为 <strong>{project.status}</strong>。如果这是刚导入的项目，请确认 worker 容器正在运行，
              然后稍后刷新本页查看字幕与时间轴结果。
            </p>
          )}
        </section>
      </main>
    );
  }

  return (
    <main className="site-shell">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Project Detail</p>
          <h2>{project.title}</h2>
        </div>
        <Link href="/" className="secondary-button">
          返回首页
        </Link>
      </div>
      <ProjectPlayer viewModel={viewModel} />
    </main>
  );
}
