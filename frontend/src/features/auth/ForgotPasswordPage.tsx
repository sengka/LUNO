import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useMutation } from '@tanstack/react-query'
import { ArrowLeftIcon, MailCheckIcon } from 'lucide-react'
import { Logo } from '@/components/Logo'
import { FormField } from '@/components/form/FormField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { ApiError } from '@/lib/api'
import { authApi } from './api'

// US-027 / FR-008 (sözleşme 3.7): Şifremi unuttum ekranı
export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [fieldError, setFieldError] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: (addr: string) => authApi.forgotPassword(addr),
  })

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = email.trim()
    if (!trimmed || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      setFieldError('Geçerli bir e-posta adresi gir.')
      return
    }
    setFieldError(null)
    mutation.mutate(trimmed)
  }

  return (
    <main className="flex min-h-svh items-center justify-center px-4 py-10">
      <div className="grid w-full max-w-md gap-6">
        <Logo className="justify-self-center" />

        <Card>
          <CardContent className="grid gap-5 pt-6">
            <div className="grid gap-1">
              <h1 className="text-xl font-semibold text-brand">Şifremi unuttum</h1>
              <p className="text-sm text-muted-foreground">
                Kayıtlı e-posta adresini gir, şifre yenileme bağlantısını gönderelim.
              </p>
            </div>

            {mutation.isSuccess ? (
              <div className="grid gap-4">
                <Alert>
                  <MailCheckIcon className="size-4" />
                  <AlertDescription>{mutation.data.message}</AlertDescription>
                </Alert>
                <Button asChild variant="outline">
                  <Link to="/giris">
                    <ArrowLeftIcon className="size-4" />
                    Giriş sayfasına dön
                  </Link>
                </Button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} noValidate className="grid gap-4">
                <FormField id="forgot-email" label="E-posta" error={fieldError ?? undefined}>
                  <Input
                    id="forgot-email"
                    type="email"
                    autoComplete="email"
                    placeholder="ornek@mail.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    aria-invalid={!!fieldError}
                    disabled={mutation.isPending}
                  />
                </FormField>

                {mutation.isError && (
                  <Alert variant="destructive" role="alert">
                    <AlertDescription>
                      {mutation.error instanceof ApiError
                        ? mutation.error.message
                        : 'İstek gönderilemedi. Lütfen tekrar dene.'}
                    </AlertDescription>
                  </Alert>
                )}

                <Button type="submit" disabled={mutation.isPending}>
                  {mutation.isPending ? 'Gönderiliyor…' : 'Yenileme bağlantısı gönder'}
                </Button>

                <Link
                  to="/giris"
                  className="inline-flex items-center justify-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
                >
                  <ArrowLeftIcon className="size-4" />
                  Giriş sayfasına dön
                </Link>
              </form>
            )}
          </CardContent>
        </Card>
      </div>
    </main>
  )
}
