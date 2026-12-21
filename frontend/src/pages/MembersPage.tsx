import { ChevronRight, Plus, Search, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { membersApi } from "@/api/client";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { calcAge, type Member } from "@/types";

export function MembersPage() {
  const navigate = useNavigate();
  const [members, setMembers] = useState<Member[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [target, setTarget] = useState<Member | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      setMembers(await membersApi.list());
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载成员失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = members.filter((m) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      m.name.toLowerCase().includes(q) ||
      (m.relation ?? "").toLowerCase().includes(q) ||
      (m.allergies ?? "").toLowerCase().includes(q) ||
      (m.chronic_diseases ?? "").toLowerCase().includes(q)
    );
  });

  const handleDelete = async () => {
    if (!target || deleting) return;
    setDeleteError(null);
    try {
      setDeleting(true);
      await membersApi.delete(target.id);
      setTarget(null);
      await load();
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : "删除失败");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">家庭成员</h1>
          <p className="text-sm text-muted-foreground mt-1">管理成员基础档案、过敏史与慢性病信息</p>
        </div>
        <Button onClick={() => navigate("/members/add")}>
          <Plus className="size-4" />
          添加成员
        </Button>
      </div>

      <div className="relative max-w-sm">
        <Search className="size-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
        <Input
          aria-label="搜索成员"
          placeholder="搜索姓名、关系、过敏史…"
          className="pl-9"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3].map((k) => (
            <div key={k} className="h-28 rounded-xl bg-muted animate-pulse" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center space-y-3">
            <p className="text-sm text-muted-foreground">
              {members.length === 0 ? "还没有添加家庭成员" : "未找到匹配的成员"}
            </p>
            {members.length === 0 && (
              <Button onClick={() => navigate("/members/add")}>添加第一位成员</Button>
            )}
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((m) => {
            const age = calcAge(m.birthday);
            return (
              <Card key={m.id} className="relative hover:border-primary/40 transition-colors">
                <CardContent className="space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <Link
                      to={`/members/${m.id}`}
                      className="flex items-center gap-3 min-w-0 flex-1"
                    >
                      <div className="size-11 rounded-full bg-primary/15 text-primary flex items-center justify-center font-semibold shrink-0">
                        {m.name.slice(0, 1)}
                      </div>
                      <div className="min-w-0">
                        <div className="font-semibold truncate">{m.name}</div>
                        <div className="text-xs text-muted-foreground flex flex-wrap gap-x-2">
                          {m.relation && <span>{m.relation}</span>}
                          {age && <span>{age}</span>}
                          {m.blood_type && <span>{m.blood_type}</span>}
                        </div>
                      </div>
                    </Link>
                    <div className="flex items-center gap-1 shrink-0">
                      <Button
                        variant="ghost"
                        size="icon"
                        className="size-8 text-muted-foreground hover:text-destructive"
                        aria-label={`删除 ${m.name}`}
                        onClick={() => {
                          setDeleteError(null);
                          setTarget(m);
                        }}
                      >
                        <Trash2 className="size-4" />
                      </Button>
                      <Button variant="ghost" size="icon" className="size-8" asChild>
                        <Link to={`/members/${m.id}`} aria-label={`查看 ${m.name}`}>
                          <ChevronRight className="size-4" />
                        </Link>
                      </Button>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant="secondary">{m.record_count} 条记录</Badge>
                    {m.abnormal_count > 0 && (
                      <Badge variant="danger">{m.abnormal_count} 项异常</Badge>
                    )}
                    {m.allergies && (
                      <Badge
                        variant="warning"
                        className="max-w-full whitespace-normal break-words text-left"
                      >
                        过敏：{m.allergies}
                      </Badge>
                    )}
                    {m.chronic_diseases && (
                      <Badge
                        variant="outline"
                        className="max-w-full whitespace-normal break-words text-left"
                      >
                        慢性病：{m.chronic_diseases}
                      </Badge>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={target !== null}
        title="删除家庭成员"
        description={
          target
            ? `确定要删除「${target.name}」吗？该成员关联的所有记录、附件、体检指标、症状和用药也会一并删除且不可恢复。`
            : ""
        }
        error={deleteError}
        confirmLabel="确认删除"
        destructive
        loading={deleting}
        onCancel={() => setTarget(null)}
        onConfirm={() => void handleDelete()}
      />
    </div>
  );
}
