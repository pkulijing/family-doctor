import { ArrowLeft } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { membersApi, symptomsApi } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { BODY_PARTS, COMMON_SYMPTOMS, type Member } from "@/types";

export function SymptomFormPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const mountedRef = useRef(true);

  const [members, setMembers] = useState<Member[]>([]);
  const [memberId, setMemberId] = useState(searchParams.get("member_id") ?? "");
  const [symptom, setSymptom] = useState("");
  const [severity, setSeverity] = useState(5);
  const [bodyParts, setBodyParts] = useState<string[]>([]);
  const [description, setDescription] = useState("");
  const [triggers, setTriggers] = useState("");
  const [reliefMethods, setReliefMethods] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    membersApi
      .list()
      .then((list) => {
        if (!active) return;
        setMembers(list);
        if (!searchParams.get("member_id") && list.length > 0) {
          setMemberId(list[0].id);
        }
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "加载成员失败");
      });
    return () => {
      active = false;
    };
  }, [searchParams]);

  const togglePart = (part: string) => {
    setBodyParts((prev) =>
      prev.includes(part) ? prev.filter((p) => p !== part) : [...prev, part],
    );
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!memberId) {
      setError("请选择家庭成员");
      return;
    }
    if (!symptom.trim()) {
      setError("请填写症状描述");
      return;
    }
    setError(null);
    setSaving(true);
    try {
      await symptomsApi.create({
        member_id: memberId,
        symptom: symptom.trim(),
        severity,
        body_parts: bodyParts,
        description: description.trim() || null,
        triggers: triggers.trim() || null,
        relief_methods: reliefMethods.trim() || null,
      });
      if (mountedRef.current) navigate(`/members/${memberId}`, { replace: true });
    } catch (err) {
      if (mountedRef.current) setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      if (mountedRef.current) setSaving(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto space-y-5">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="icon" onClick={() => navigate(-1)} aria-label="返回">
          <ArrowLeft className="size-4" />
        </Button>
        <h1 className="text-xl font-bold">记录不适症状</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">症状日记</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            {error && (
              <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                {error}
              </div>
            )}

            <div className="space-y-1.5">
              <Label htmlFor="sym-member">家庭成员</Label>
              <select
                id="sym-member"
                value={memberId}
                onChange={(e) => setMemberId(e.target.value)}
                required
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
              >
                <option value="">请选择成员</option>
                {members.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-2">
              <Label htmlFor="sym-text">主要症状</Label>
              <Input
                id="sym-text"
                placeholder="如：头痛、低烧、胃胀"
                value={symptom}
                onChange={(e) => setSymptom(e.target.value)}
                required
              />
              <div className="flex flex-wrap gap-1.5">
                {COMMON_SYMPTOMS.map((item) => (
                  <Button
                    key={item}
                    size="sm"
                    variant={symptom === item ? "default" : "outline"}
                    onClick={() => setSymptom(item)}
                    className="h-7 text-xs px-2.5"
                  >
                    {item}
                  </Button>
                ))}
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="sym-severity">严重程度</Label>
                <span className="text-sm font-semibold">{severity} / 10</span>
              </div>
              <input
                id="sym-severity"
                type="range"
                min={1}
                max={10}
                value={severity}
                onChange={(e) => setSeverity(Number(e.target.value))}
                className="w-full accent-primary cursor-pointer"
              />
              <div className="flex justify-between text-xs text-muted-foreground">
                <span>轻微 (1)</span>
                <span>中等 (5)</span>
                <span>严重 (10)</span>
              </div>
            </div>

            <div className="space-y-2">
              <Label>涉及部位（可多选）</Label>
              <div className="flex flex-wrap gap-1.5">
                {BODY_PARTS.map((part) => {
                  const selected = bodyParts.includes(part);
                  return (
                    <Button
                      key={part}
                      size="sm"
                      variant={selected ? "default" : "outline"}
                      onClick={() => togglePart(part)}
                      className="h-7 text-xs px-2.5"
                    >
                      {part}
                    </Button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="sym-desc">详细描述</Label>
              <Textarea
                id="sym-desc"
                rows={3}
                placeholder="持续时间、发作规律等"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <Label htmlFor="sym-triggers">可能诱因</Label>
                <Input
                  id="sym-triggers"
                  placeholder="如：熬夜、受凉、饮食"
                  value={triggers}
                  onChange={(e) => setTriggers(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="sym-relief">缓解方法</Label>
                <Input
                  id="sym-relief"
                  placeholder="如：休息、热敷、服药"
                  value={reliefMethods}
                  onChange={(e) => setReliefMethods(e.target.value)}
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => navigate(-1)}>
                取消
              </Button>
              <Button type="submit" disabled={saving || members.length === 0}>
                {saving ? "保存中…" : "保存记录"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
