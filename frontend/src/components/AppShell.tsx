import { Activity, FileText, Home, Monitor, Moon, Plus, Settings, Sun, Users } from "lucide-react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";

import { useTheme } from "@/components/theme-provider";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { to: "/", label: "首页", icon: Home, match: (p: string) => p === "/" },
  {
    to: "/members",
    label: "成员",
    icon: Users,
    match: (p: string) => p.startsWith("/members"),
  },
  {
    to: "/records",
    label: "记录",
    icon: FileText,
    match: (p: string) => p.startsWith("/records"),
  },
  {
    to: "/indicators",
    label: "指标",
    icon: Activity,
    match: (p: string) => p.startsWith("/indicators"),
  },
  {
    to: "/settings",
    label: "设置",
    icon: Settings,
    match: (p: string) => p.startsWith("/settings"),
  },
] as const;

function shouldHideMobileTabBar(pathname: string): boolean {
  return (
    pathname.endsWith("/add") ||
    pathname.endsWith("/edit") ||
    pathname.startsWith("/symptoms") ||
    /^\/records\/[^/]+$/.test(pathname) ||
    /^\/members\/[^/]+$/.test(pathname)
  );
}

export function AppShell() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { theme, setTheme } = useTheme();
  const hideMobileNav = shouldHideMobileTabBar(pathname);

  const cycleTheme = () => {
    const order = ["dark", "light", "system"] as const;
    const next = order[(order.indexOf(theme) + 1) % order.length];
    setTheme(next);
  };

  const ThemeIcon = theme === "dark" ? Moon : theme === "light" ? Sun : Monitor;
  const themeLabel = theme === "dark" ? "深色" : theme === "light" ? "浅色" : "跟随系统";

  return (
    <div className="min-h-[100dvh] w-full max-w-full overflow-x-clip bg-background text-foreground flex">
      {/* 桌面端左侧固定导航 */}
      <aside className="hidden md:flex md:w-60 md:shrink-0 md:flex-col md:fixed md:inset-y-0 border-r bg-sidebar text-sidebar-foreground">
        <div className="flex items-center gap-2.5 px-5 h-16 border-b border-sidebar-border">
          <div className="size-8 rounded-lg bg-primary text-primary-foreground flex items-center justify-center font-bold text-sm">
            医
          </div>
          <div className="min-w-0">
            <div className="font-semibold text-sm leading-tight truncate">家庭医生</div>
            <div className="text-xs text-muted-foreground leading-tight truncate">家庭健康档案</div>
          </div>
        </div>

        <div className="p-3">
          <Button className="w-full justify-start" onClick={() => navigate("/records/add")}>
            <Plus className="size-4" />
            新建记录
          </Button>
        </div>

        <nav className="flex-1 px-3 py-1 space-y-1" aria-label="主导航">
          {NAV_ITEMS.map(({ to, label, icon: Icon, match }) => {
            const active = match(pathname);
            return (
              <Link
                key={to}
                to={to}
                className={cn(
                  "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-sidebar-accent text-sidebar-accent-foreground"
                    : "text-muted-foreground hover:bg-sidebar-accent/60 hover:text-foreground",
                )}
              >
                <Icon className="size-4 shrink-0" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-sidebar-border">
          <Button
            variant="ghost"
            size="sm"
            className="w-full justify-start text-muted-foreground"
            onClick={cycleTheme}
          >
            <ThemeIcon className="size-4" />
            主题：{themeLabel}
          </Button>
        </div>
      </aside>

      {/* 主内容区域 */}
      <div className="flex-1 md:pl-60 min-w-0 max-w-full flex flex-col">
        {/* 移动端顶部栏 */}
        <header className="md:hidden sticky top-0 z-30 h-12 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80 px-4 flex items-center justify-between gap-2">
          <Link to="/" className="flex items-center gap-2 min-w-0">
            <div className="size-7 rounded-md bg-primary text-primary-foreground flex items-center justify-center font-bold text-xs shrink-0">
              医
            </div>
            <span className="font-semibold text-sm truncate">家庭医生</span>
          </Link>
          <Button
            variant="ghost"
            size="icon"
            className="size-8 text-muted-foreground shrink-0"
            onClick={cycleTheme}
            aria-label={`切换主题（当前：${themeLabel}）`}
          >
            <ThemeIcon className="size-4" />
          </Button>
        </header>

        <main
          className={cn(
            "flex-1 w-full max-w-6xl mx-auto px-4 py-4 md:px-8 md:py-6",
            !hideMobileNav && "pb-[calc(5rem+env(safe-area-inset-bottom))] md:pb-8",
          )}
        >
          <Outlet />
        </main>
      </div>

      {/* 移动端底部 5 Tab 导航 */}
      {!hideMobileNav && (
        <nav
          aria-label="底部导航"
          className="md:hidden fixed bottom-0 left-0 right-0 z-40 border-t bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80 pb-[env(safe-area-inset-bottom)] shadow-[0_-1px_10px_rgba(0,0,0,0.12)]"
        >
          <div className="grid grid-cols-5 h-16">
            {NAV_ITEMS.map(({ to, label, icon: Icon, match }) => {
              const active = match(pathname);
              return (
                <Link
                  key={to}
                  to={to}
                  className={cn(
                    "flex flex-col items-center justify-center gap-1 text-[11px] font-medium transition-colors",
                    active ? "text-primary" : "text-muted-foreground",
                  )}
                >
                  <Icon className={cn("size-5", active && "stroke-[2.25]")} />
                  <span>{label}</span>
                </Link>
              );
            })}
          </div>
        </nav>
      )}
    </div>
  );
}
