import { Suspense } from "react";
import { Board } from "@/components/board";

async function BoardFor({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Board key={id} id={id} />;
}

export default function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <BoardFor params={params} />
    </Suspense>
  );
}
