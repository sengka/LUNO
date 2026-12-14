import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, Outlet, useMatch, useNavigate } from 'react-router'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  BellIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  LayoutGridIcon,
  LogOutIcon,
  MenuIcon,
  MoonIcon,
  PlusIcon,
  SunIcon,
  UserIcon,
  UsersIcon,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { Logo } from '@/components/Logo'
import { UserAvatar } from '@/components/UserAvatar'
import { authApi } from '@/features/auth/api'
import { useAuth } from '@/features/auth/auth-context'
import { NotificationBell } from '@/features/notifications/NotificationBell'
import { notificationKeys, notificationsApi } from '@/features/notifications/api'
import { ProjectCreateDialog } from '@/features/projects/ProjectCreateDialog'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'
import { ProjectChatbot } from '@/features/ai/ProjectChatbot'
import { applyTheme } from '@/lib/theme'
import { cn } from '@/lib/utils'
import type { User } from '@/types/api'

const linkClass = (isActive: boolean) =>
  cn(
    'flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold transition-colors',
    isActive
      ? 'bg-sidebar-accent text-sidebar-accent-foreground'
      : 'text-sidebar-foreground hover:bg-white/5 hover:text-white',
  )

function SectionTitle({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex items-center justify-between px-3 pt-2 pb-1">
      <span className="text-[11px] font-extrabold tracking-[0.12em] text-sidebar-muted">{children}</span>
      {action}
    </div>
  )
}

// Açık projenin görünümleri. İş yükü, Yapay zekâ ve Raporlar yalnızca proje yöneticisine (#388).
function ProjectSubNav({ projectId, onNavigate }: { projectId: number; onNavigate?: () => void }) {
  const isProjectAdmin = useIsProjectAdmin(projectId)
  const base = `/projeler/${projectId}`
  const views: [string, string][] = [
    ['/genel-bakis', 'Genel bakış'],
    ['', 'Kanban'],
    ['/takvim', 'Takvim'],
    ['/gantt', 'Gantt'],
    ['/sprintler', 'Sprintler'],
    ['/oneriler', 'Öneriler'],
    ...(isProjectAdmin
      ? ([
          ['/is-yuku', 'İş yükü'],
          ['/yapay-zeka', 'Yapay zekâ'],
          ['/raporlar', 'Raporlar'],
        ] as [string, string][])
      : []),
    ['/dosyalar', 'Dosyalar'],
    ['/ekip', 'Ekip'],
  ]
  return (
    <div className="mb-1 ml-[17px] grid grid-cols-1 border-l border-sidebar-border pl-3">
      {views.map(([path, label]) => (
        <NavLink
          key={path}
          to={base + path}
          end
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              'rounded-md px-2.5 py-1.5 text-[13px] font-semibold transition-colors',
              isActive ? 'bg-sidebar-accent text-white' : 'text-sidebar-foreground hover:bg-white/5 hover:text-white',
            )
          }
        >
          {label}
        </NavLink>
      ))}
    </div>
  )
}

const PROJECT_DOTS = ['#8C7CF0', '#F2A7C9', '#7FC8F8', '#F5B83D', '#3DDC97']
const SIDEBAR_PROJECT_LIMIT = 8

function SidebarContent({ user, isAdmin, onNavigate }: { user: User; isAdmin: boolean; onNavigate?: () => void }) {
  const projectMatch = useMatch('/projeler/:projectId/*')
  const routeProjectId = Number(projectMatch?.params.projectId)
  const activeProjectId = Number.isSafeInteger(routeProjectId) && routeProjectId > 0 ? routeProjectId : null

  // Bildirim zili ve proje asistanıyla aynı sorgular: ek istek atılmaz
  const projects = useQuery({
    queryKey: ['projects', 'names'],
    queryFn: notificationsApi.projectNames,
    staleTime: 5 * 60 * 1000,
  })
  const notifications = useQuery({
    queryKey: notificationKeys.preview,
    queryFn: () => notificationsApi.list({ limit: 5 }),
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  })
  const unread = notifications.data?.unread_count ?? 0
  const projectList = projects.data?.items ?? []

  return (
    <div className="flex h-full flex-col gap-5 overflow-x-hidden overflow-y-auto bg-sidebar p-4 text-sidebar-foreground">
      <Logo className="px-2 pt-2" tone="light" />

      <nav className="grid grid-cols-1 gap-5" aria-label="Ana menü">
        <div className="grid gap-1">
          <NavLink to="/" end onClick={onNavigate} className={({ isActive }) => linkClass(isActive)}>
            <LayoutGridIcon className="size-5" />
            Kontrol Paneli
          </NavLink>
          <NavLink to="/bildirimler" onClick={onNavigate} className={({ isActive }) => linkClass(isActive)}>
            <BellIcon className="size-5" />
            <span className="flex-1">Bildirimler</span>
            {unread > 0 && (
              <span
                className="min-w-5 rounded-full bg-[#FF8E98] px-1.5 text-center text-[11px] font-extrabold text-[#3D0A0C]"
                aria-label={`${unread} okunmamış bildirim`}
              >
                {unread > 99 ? '99+' : unread}
              </span>
            )}
          </NavLink>
        </div>

        <div className="grid grid-cols-1 gap-0.5">
          <SectionTitle
            action={
              <NavLink to="/projeler" end onClick={onNavigate} className="text-xs font-bold text-[#D3B8F7] hover:text-white">
                Tümü
              </NavLink>
            }
          >
            PROJELERİM
          </SectionTitle>
          {projectList.slice(0, SIDEBAR_PROJECT_LIMIT).map((project, index) => {
            const open = project.id === activeProjectId
            return (
              <div key={project.id} className="grid grid-cols-1">
                <NavLink
                  to={`/projeler/${project.id}`}
                  onClick={onNavigate}
                  aria-expanded={open}
                  className={cn(
                    'flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-bold text-white transition-colors hover:bg-white/5',
                  )}
                >
                  <span className="size-2.5 shrink-0 rounded-[3px]" style={{ background: PROJECT_DOTS[index % PROJECT_DOTS.length] }} />
                  <span className="min-w-0 flex-1 truncate" title={project.name}>{project.name}</span>
                  <ChevronRightIcon className={cn('size-4 text-sidebar-muted transition-transform', open && 'rotate-90')} />
                </NavLink>
                {open && <ProjectSubNav projectId={project.id} onNavigate={onNavigate} />}
              </div>
            )
          })}
          {projects.isSuccess && projectList.length === 0 && (
            <p className="px-3 py-1 text-xs text-sidebar-muted">Henüz bir projen yok.</p>
          )}
          {/* #388: herkes proje oluşturabilir */}
          <ProjectCreateDialog
            trigger={
              <button
                type="button"
                className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] font-bold text-sidebar-muted transition-colors hover:bg-white/5 hover:text-white"
              >
                <PlusIcon className="size-4" />
                Yeni proje
              </button>
            }
          />
        </div>

        {/* Sistem rolü yalnızca Kullanıcılar sayfası için (US-004) */}
        {isAdmin && (
          <div className="grid gap-1">
            <SectionTitle>YÖNETİM</SectionTitle>
            <NavLink to="/kullanicilar" onClick={onNavigate} className={({ isActive }) => linkClass(isActive)}>
              <UsersIcon className="size-5" />
              Kullanıcılar
            </NavLink>
          </div>
        )}
      </nav>

      <NavLink
        to="/profil"
        onClick={onNavigate}
        className={({ isActive }) =>
          cn(
            'mt-auto flex items-center gap-3 rounded-xl p-3 transition-colors',
            isActive ? 'bg-sidebar-accent' : 'bg-white/5 hover:bg-white/10',
          )
        }
      >
        <UserAvatar user={user} />
        <div className="grid min-w-0">
          <span className="truncate text-sm font-bold text-white">{user.full_name}</span>
          <span className="truncate text-xs text-sidebar-muted">{user.email}</span>
        </div>
      </NavLink>
    </div>
  )
}

export function AppLayout() {
  const { user, isAdmin, signOut } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [signingOut, setSigningOut] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [savingTheme, setSavingTheme] = useState(false)

  // FR-065: giriş yapıldığında ve kullanıcı değiştiğinde kayıtlı tema uygulanır
  useEffect(() => {
    if (user) applyTheme(user.theme)
  }, [user])

  // US-003: token silinir, giriş sayfasına dönülür
  const handleSignOut = async () => {
    setSigningOut(true)
    await signOut()
    navigate('/giris', { replace: true })
  }

  // Önce ekranda uygula, sonra kaydet. Kayıt başarısız olursa eski temaya dön.
  const handleToggleTheme = async () => {
    if (!user) return
    const next = user.theme === 'DARK' ? 'LIGHT' : 'DARK'
    setSavingTheme(true)
    applyTheme(next)
    try {
      const updated = await authApi.updateProfile({ theme: next })
      queryClient.setQueryData(['auth', 'me'], updated)
    } catch {
      applyTheme(user.theme)
      toast.error('Tema kaydedilemedi, lütfen tekrar dene.')
    } finally {
      setSavingTheme(false)
    }
  }

  if (!user) return null

  return (
    <div className="min-h-svh lg:pl-64">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 bg-sidebar lg:block">
        <SidebarContent user={user} isAdmin={isAdmin} />
      </aside>

      <header className="sticky top-0 z-10 flex h-16 items-center gap-3 border-b bg-background/90 px-4 backdrop-blur sm:px-6">
        {/* Mobilde yan menü açılır panel olarak gelir */}
        <Sheet open={mobileMenuOpen} onOpenChange={setMobileMenuOpen}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Menüyü aç">
              <MenuIcon />
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-72 border-none bg-sidebar p-0">
            <SheetTitle className="sr-only">Menü</SheetTitle>
            <SheetDescription className="sr-only">Sayfalar arasında gezin</SheetDescription>
            <SidebarContent user={user} isAdmin={isAdmin} onNavigate={() => setMobileMenuOpen(false)} />
          </SheetContent>
        </Sheet>

        <Logo className="lg:hidden" />

        <div className="ml-auto flex items-center gap-2">
          {/* US-021: okunmamış bildirim sayısı ve son bildirimler */}
          <NotificationBell />

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" className="h-auto gap-2 px-2 py-1.5">
                <UserAvatar user={user} className="size-8" />
                <span className="hidden text-sm font-semibold sm:inline">{user.full_name.split(' ')[0]}</span>
                <ChevronDownIcon className="hidden size-4 text-muted-foreground sm:block" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56">
              <DropdownMenuLabel className="grid gap-0.5">
                <span className="truncate">{user.full_name}</span>
                <span className="truncate text-xs font-normal text-muted-foreground">{user.email}</span>
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem onSelect={() => navigate('/profil')}>
                <UserIcon />
                Profilim
              </DropdownMenuItem>
              <DropdownMenuItem disabled={savingTheme} onSelect={handleToggleTheme}>
                {user.theme === 'DARK' ? <SunIcon /> : <MoonIcon />}
                {user.theme === 'DARK' ? 'Aydınlık temaya geç' : 'Karanlık temaya geç'}
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" disabled={signingOut} onSelect={handleSignOut}>
                <LogOutIcon />
                Çıkış yap
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          <div className="hidden h-8 w-px bg-border sm:block" />

          {/* Mockup'taki gibi çıkış üst barda da görünür */}
          <Button
            variant="ghost"
            className="hidden text-muted-foreground sm:inline-flex"
            disabled={signingOut}
            onClick={handleSignOut}
          >
            <LogOutIcon />
            Çıkış yap
          </Button>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <Outlet />
        {/* US-054: proje asistanı her sayfada sağ altta */}
        <ProjectChatbot />
      </main>
    </div>
  )
}
