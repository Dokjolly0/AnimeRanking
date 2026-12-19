"use client";

import { useParams } from "next/navigation";

import { ComingSoon } from "@/components/coming-soon";

export default function AnimeDetailPage() {
  const params = useParams<{ id: string }>();
  return <ComingSoon title={`Scheda anime #${params.id}`} />;
}
