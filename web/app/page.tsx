"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, usingFake } from "@/lib/api";

export default function Home() {
  const router = useRouter();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.listBrands().then(brands => {
      const project = brands.flatMap(b => b.projects)[0];
      if (active) router.replace(usingFake ? "/p/exam-season" : project ? "/p/"+project.id : "/new");
    }, e => setError(e.message));
    return () => { active = false; };
  }, [router]);
  return <p className="p-8 text-sm text-muted">{error || "Opening ReelLab…"}</p>;
}
