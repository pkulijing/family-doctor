import { ArrowLeft } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { membersApi } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { BLOOD_TYPES, type Gender, RELATIONS } from "@/types";

export function MemberFormPage() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const mountedRef = useRef(true);

  const [name, setName] = useState("");
  const [relation, setRelation] = useState("");
  const [gender, setGender] = useState<Gender | "">("");
  const [birthday, setBirthday] = useState("");
  const [bloodType, setBloodType] = useState("");
  const [allergies, setAllergies] = useState("");
  const [chronicDiseases, setChronicDiseases] = useState("");
  const [loading, setLoading] = useState(isEdit);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    setError(null);
    setName("");
    setRelation("");
    setGender("");
    setBirthday("");
    setBloodType("");
    setAllergies("");
    setChronicDiseases("");
    if (!id) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    membersApi
      .get(id)
      .then((m) => {
        if (!active) return;
        setName(m.name);
        setRelation(m.relation ?? "");
        setGender(m.gender ?? "");
        setBirthday(m.birthday ?? "");
        setBloodType(m.blood_type ?? "");
        setAllergies(m.allergies ?? "");
        setChronicDiseases(m.chronic_diseases ?? "");
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "加载成员信息失败");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("请输入姓名");
      return;
    }
    setError(null);
    setSaving(true);
    try {
      const payload = {
        name: name.trim(),
        relation: relation || null,
        gender: gender || null,
        birthday: birthday || null,
        blood_type: bloodType || null,
        allergies: allergies.trim() || null,
        chronic_diseases: chronicDiseases.trim() || null,
      };
      if (id) {
        await membersApi.update(id, payload);
        if (mountedRef.current) navigate(`/members/${id}`, { replace: true });
      } else {
        const created = await membersApi.create(payload);
        if (mountedRef.current) navigate(`/members/${created.id}`, { replace: true });
      }
    } catch (err) {
      if (mountedRef.current) setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      if (mountedRef.current) setSaving(false);
    }
  };

  if (loading) {
    return <div className="h-64 rounded-xl bg-muted animate-pulse" />;
  }

  return (
    <div className="max-w-2xl mx-auto space-y-5">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="icon" onClick={() => navigate(-1)} aria-label="返回">
          <ArrowLeft className="size-4" />
        </Button>
        <h1 className="text-xl font-bold">{isEdit ? "编辑家庭成员" : "添加家庭成员"}</h1>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">基础信息与健康背景</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            {error && (
              <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                {error}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <Label htmlFor="member-name">
                  姓名 <span className="text-destructive">*</span>
                </Label>
                <Input
                  id="member-name"
                  placeholder="请输入姓名"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="member-relation">家庭关系</Label>
                <select
                  id="member-relation"
                  value={relation}
                  onChange={(e) => setRelation(e.target.value)}
                  className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                >
                  <option value="">请选择关系</option>
                  {RELATIONS.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="space-y-1.5">
                <Label htmlFor="member-gender">性别</Label>
                <select
                  id="member-gender"
                  value={gender}
                  onChange={(e) => setGender(e.target.value as Gender | "")}
                  className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                >
                  <option value="">未填写</option>
                  <option value="male">男</option>
                  <option value="female">女</option>
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="member-birthday">出生日期</Label>
                <Input
                  id="member-birthday"
                  type="date"
                  value={birthday}
                  onChange={(e) => setBirthday(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="member-blood">血型</Label>
                <select
                  id="member-blood"
                  value={bloodType}
                  onChange={(e) => setBloodType(e.target.value)}
                  className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                >
                  <option value="">未知</option>
                  {BLOOD_TYPES.map((b) => (
                    <option key={b} value={b}>
                      {b}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="member-allergies">过敏史</Label>
              <Textarea
                id="member-allergies"
                rows={2}
                placeholder="如：青霉素、磺胺类、海鲜、花粉…"
                value={allergies}
                onChange={(e) => setAllergies(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="member-chronic">慢性病与既往病史</Label>
              <Textarea
                id="member-chronic"
                rows={2}
                placeholder="如：高血压、2型糖尿病、脂肪肝…"
                value={chronicDiseases}
                onChange={(e) => setChronicDiseases(e.target.value)}
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => navigate(-1)}>
                取消
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? "保存中…" : isEdit ? "保存修改" : "创建成员"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
