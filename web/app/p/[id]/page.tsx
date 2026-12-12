import { redirect } from "next/navigation";
import { Suspense } from "react";
import { Workspace } from "@/components/workspace";

async function WorkspaceFor({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (id === "exam-season" && process.env.NEXT_PUBLIC_DEMO !== "1") redirect("/");
  return <Workspace key={id} id={id} />;
}

export default function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <WorkspaceFor params={params} />
    </Suspense>
  );
}
