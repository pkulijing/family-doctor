import { FileText, Layers, Paperclip, Plus, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { membersApi, recordsApi } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { type MedicalRecord, type Member, RECORD_TYPE_LABELS, type RecordType } from "@/types";

export function RecordsPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [members, setMembers] = useState<Member[]>([]);
  const [records, setRecords] = useState<MedicalRecord[]>([]);
  const [memberId, setMemberId] = useState(searchParams.get("member_id") ?? "");
  const [recordType, setRecordType] = useState(searchParams.get("type") ?? "");
  const [year, setYear] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    membersApi
      .list()
      .then((list) => {
        if (active) setMembers(list);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "加载成员列表失败");
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    const timer = window.setTimeout(() => {
      recordsApi
        .list({
          member_id: memberId || undefined,
          type: recordType || undefined,
          year: year || undefined,
          q: query || undefined,
        })
        .then((list) => {
          if (active) setRecords(list);
        })
        .catch((err: unknown) => {
          if (active) setError(err instanceof Error ? err.message : "加载记录失败");
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 150);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [memberId, recordType, year, query]);

  const years = useMemo(() => {
    const current = new Date().getFullYear();
    return Array.from({ length: 12 }, (_, idx) => String(current - idx));
  }, []);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">体检与就诊记录</h1>
          <p className="text-sm text-muted-foreground mt-1">
            支持按医院、标题、正文及体检指标名全文检索
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => navigate("/records/batch")}>
            <Layers className="size-4" />
            批量导入
          </Button>
          <Button onClick={() => navigate("/records/add")}>
            <Plus className="size-4" />
            新建记录
          </Button>
        </div>
      </div>

      {/* 多维筛选条 */}
      <Card>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="space-y-1">
            <Label htmlFor="filter-q" className="text-xs text-muted-foreground">
              关键词
            </Label>
            <div className="relative">
              <Search className="size-4 text-muted-foreground absolute left-2.5 top-1/2 -translate-y-1/2" />
              <Input
                id="filter-q"
                placeholder="医院 / 标题 / 指标名…"
                className="pl-8"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-1">
            <Label htmlFor="filter-member" className="text-xs text-muted-foreground">
              成员
            </Label>
            <select
              id="filter-member"
              value={memberId}
              onChange={(e) => setMemberId(e.target.value)}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">全部成员</option>
              {members.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <Label htmlFor="filter-type" className="text-xs text-muted-foreground">
              类型
            </Label>
            <select
              id="filter-type"
              value={recordType}
              onChange={(e) => setRecordType(e.target.value)}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">全部类型</option>
              {(Object.keys(RECORD_TYPE_LABELS) as RecordType[]).map((k) => (
                <option key={k} value={k}>
                  {RECORD_TYPE_LABELS[k]}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <Label htmlFor="filter-year" className="text-xs text-muted-foreground">
              年份
            </Label>
            <select
              id="filter-year"
              value={year}
              onChange={(e) => setYear(e.target.value)}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">全部年份</option>
              {years.map((y) => (
                <option key={y} value={y}>
                  {y} 年
                </option>
              ))}
            </select>
          </div>
        </CardContent>
      </Card>

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-2.5">
          {[1, 2, 3].map((k) => (
            <div key={k} className="h-20 rounded-xl bg-muted animate-pulse" />
          ))}
        </div>
      ) : records.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center space-y-3">
            <p className="text-sm text-muted-foreground">暂无符合条件的记录</p>
            <Button variant="outline" onClick={() => navigate("/records/add")}>
              添加新记录
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-2.5">
          {records.map((rec) => {
            const pdfCount = rec.attachments.filter((a) => a.kind === "pdf").length;
            return (
              <Link key={rec.id} to={`/records/${rec.id}`} className="block group">
                <Card className="transition-colors group-hover:border-primary/40">
                  <CardContent className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="flex items-start gap-3 min-w-0">
                      <div className="size-10 rounded-lg bg-muted flex items-center justify-center shrink-0 mt-0.5">
                        <FileText className="size-4 text-primary" />
                      </div>
                      <div className="min-w-0 space-y-1">
                        <div className="font-semibold text-sm truncate">
                          {rec.title ?? RECORD_TYPE_LABELS[rec.type]}
                        </div>
                        <div className="text-xs text-muted-foreground flex flex-wrap gap-x-2 gap-y-0.5">
                          <span>{rec.member_name}</span>
                          {rec.hospital && <span>· {rec.hospital}</span>}
                          {rec.department && <span>· {rec.department}</span>}
                          {rec.visit_date && <span>· {rec.visit_date}</span>}
                        </div>
                        {rec.ai_summary && (
                          <p className="text-xs text-muted-foreground line-clamp-1">
                            {rec.ai_summary}
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                      {pdfCount > 0 && <Badge variant="info">PDF ×{pdfCount}</Badge>}
                      {rec.attachments.length > 0 && (
                        <Badge variant="outline">
                          <Paperclip className="size-3" />
                          {rec.attachments.length}
                        </Badge>
                      )}
                      {rec.indicator_count > 0 && (
                        <Badge variant="outline">{rec.indicator_count} 项指标</Badge>
                      )}
                      {rec.abnormal_count > 0 && (
                        <Badge variant="danger">{rec.abnormal_count} 异常</Badge>
                      )}
                      <Badge variant="secondary">{RECORD_TYPE_LABELS[rec.type]}</Badge>
                    </div>
                  </CardContent>
                </Card>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
