import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { Card, CardContent } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Logo } from '@/components/Logo'
import happyMascot from '@/assets/chatbot/luno-mutlu.png'
import { LoginForm } from './LoginForm'
import { RegisterForm } from './RegisterForm'

type AuthTab = 'giris' | 'kayit'

// Wireframe: docs/tasarim/01-giris-kayit.png
export function AuthPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const [registeredEmail, setRegisteredEmail] = useState('')

  const tab: AuthTab = location.pathname === '/kayit' ? 'kayit' : 'giris'

  // Sekme adresle aynı kalsın: /giris ve /kayit. Geldiği sayfa bilgisi (state) korunur.
  const changeTab = (value: string) => {
    navigate(`/${value}`, { replace: true, state: location.state })
  }

  const handleRegistered = (email: string) => {
    setRegisteredEmail(email)
    changeTab('giris')
  }

  return (
    <div className="grid min-h-svh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <BrandPanel />

      <main className="flex items-center justify-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-md">
          <Logo className="mb-8 lg:hidden" />

          <Tabs value={tab} onValueChange={changeTab} className="gap-4">
            <TabsList className="grid w-full grid-cols-2">
              <TabsTrigger value="giris">Giriş yap</TabsTrigger>
              <TabsTrigger value="kayit">Kayıt ol</TabsTrigger>
            </TabsList>

            <Card>
              <CardContent>
                <TabsContent value="giris">
                  {/* key: kayıttan sonra e-posta alanı yeni değerle dolsun */}
                  <LoginForm key={registeredEmail} defaultEmail={registeredEmail} />
                </TabsContent>
                <TabsContent value="kayit">
                  <RegisterForm onRegistered={handleRegistered} />
                </TabsContent>
              </CardContent>
            </Card>
          </Tabs>
        </div>
      </main>
    </div>
  )
}

function BrandPanel() {
  return (
    <aside className="relative hidden overflow-hidden bg-sidebar p-12 text-white lg:flex lg:flex-col">
      {/* Gece gökyüzü: küçük yıldızlar */}
      <svg className="pointer-events-none absolute inset-0 size-full opacity-60" aria-hidden="true">
        <circle cx="82%" cy="9%" r="2" fill="#fff" />
        <circle cx="68%" cy="21%" r="1.4" fill="#fff" />
        <circle cx="90%" cy="33%" r="1.6" fill="#D3B8F7" />
        <circle cx="58%" cy="6%" r="1.2" fill="#fff" />
        <circle cx="76%" cy="52%" r="1.3" fill="#fff" />
        <circle cx="48%" cy="30%" r="1" fill="#fff" />
        <circle cx="93%" cy="70%" r="1.5" fill="#fff" />
        <circle cx="40%" cy="86%" r="1.2" fill="#D3B8F7" />
      </svg>

      <Logo className="relative" tone="light" />

      <div className="relative my-auto max-w-md">
        <h1 className="text-5xl leading-tight font-bold text-white">
          Projelerini baştan sona tek yerde yönet
        </h1>
        <p className="mt-6 text-lg text-sidebar-foreground">
          Planlarını netleştir, ekibinle birlikte ilerle. Her adımda, her projede LUNO yanında.
        </p>
        <p className="mt-6 flex flex-wrap gap-2 text-sm font-bold text-[#D3B8F7]">
          <span>Launch</span><span aria-hidden="true">·</span><span>Unite</span><span aria-hidden="true">·</span>
          <span>Navigate</span><span aria-hidden="true">·</span><span>Organize</span>
        </p>
      </div>

      <div className="relative flex items-end justify-between gap-4">
        <p className="text-sm font-semibold text-sidebar-foreground">Daha düzenli projeler. Daha güçlü ekipler.</p>
        <img src={happyMascot} alt="" className="size-36 object-contain" />
      </div>
    </aside>
  )
}
