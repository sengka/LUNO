import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useMutation } from '@tanstack/react-query'
import { CheckCircle2Icon } from 'lucide-react'
import { Logo } from '@/components/Logo'
import { FormField } from '@/components/form/FormField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { ApiError } from '@/lib/api'
import { authApi } from './api'

// US-027 / FR-008 (sözleşme 3.8): Şifre yenileme ekranı (/sifre-yenile?token=...)
export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token')?.trim() ?? ''
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [fieldError, setFieldError] = useState<string | null>(null)

  const mutation = useMutation({
    mutationFn: () => authApi.resetPassword({ token, new_password: password }),
  })

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (password.length < 8) {
      setFieldError('Şifre en az 8 karakter olmalıdır.')
      return
    }
    if (new TextEncoder().encode(password).length > 72) {
      setFieldError('Şifre en fazla 72 bayt olabilir.')
      return
    }
    if (password !== confirm) {
      setFieldError('Şifreler birbiriyle eşleşmiyor.')
      return
    }
    setFieldError(null)
    mutation.mutate()
  }

  const isExpiredOrInvalid =
    !token || (mutation.error instanceof ApiError && mutation.error.code === 'RESET_TOKEN_INVALID')

  return (
    <main className="flex min-h-svh items-center justify-center px-4 py-10">
      <div className="grid w-full max-w-md gap-6">
        <Logo className="justify-self-center" />

        <Card>
          <CardContent className="grid gap-5 pt-6">
            <div className="grid gap-1">
              <h1 className="text-xl font-semibold text-brand">Yeni şifre belirle</h1>
              <p className="text-sm text-muted-foreground">
                Hesabın için en az 8 karakterli yeni bir şifre oluştur.
              </p>
            </div>

            {mutation.isSuccess ? (
              <div className="grid gap-4">
                <Alert>
                  <CheckCircle2Icon className="size-4" />
                  <AlertDescription>Şifren başarıyla güncellendi. Yeni şifrenle giriş yapabilirsin.</AlertDescription>
                </Alert>
                <Button asChild>
                  <Link to="/giris">Giriş yap</Link>
                </Button>
              </div>
            ) : isExpiredOrInvalid ? (
              <div className="grid gap-4">
                <Alert variant="destructive" role="alert">
                  <AlertDescription>
                    Şifre yenileme bağlantısı geçersiz veya süresi dolmuş. Lütfen yeni bir bağlantı iste.
                  </AlertDescription>
                </Alert>
                <Button asChild variant="outline">
                  <Link to="/sifremi-unuttum">Yeni bağlantı iste</Link>
                </Button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} noValidate className="grid gap-4">
                <FormField id="new-password" label="Yeni şifre" error={fieldError ?? undefined}>
                  <Input
                    id="new-password"
                    type="password"
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    disabled={mutation.isPending}
                  />
                </FormField>

                <FormField id="confirm-password" label="Yeni şifre (tekrar)">
                  <Input
                    id="confirm-password"
                    type="password"
                    autoComplete="new-password"
                    value={confirm}
                    onChange={(e) => setConfirm(e.target.value)}
                    disabled={mutation.isPending}
                  />
                </FormField>

                {mutation.isError && (
                  <Alert variant="destructive" role="alert">
                    <AlertDescription>
                      {mutation.error instanceof ApiError
                        ? mutation.error.message
                        : 'Şifre güncellenemedi. Lütfen tekrar dene.'}
                    </AlertDescription>
                  </Alert>
                )}

                <Button type="submit" disabled={mutation.isPending}>
                  {mutation.isPending ? 'Kaydediliyor…' : 'Şifreyi güncelle'}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </div>
    </main>
  )
}
