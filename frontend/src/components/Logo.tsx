import { useId } from 'react'
import { cn } from '@/lib/utils'

// LUNO logosu: lavanta hilal ve yıldız. Koyu zeminde (menü) yazı açık renk olur.
export function Logo({ className, tone = 'default' }: { className?: string; tone?: 'default' | 'light' }) {
  const id = useId()
  return (
    <div className={cn('flex items-center gap-2', className)}>
      <svg viewBox="0 0 100 100" className="size-9" aria-hidden="true">
        <defs>
          <linearGradient id={`${id}-g`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#D3B8F7" />
            <stop offset="1" stopColor="#8C7CF0" />
          </linearGradient>
          <mask id={`${id}-m`}>
            <rect width="100" height="100" fill="#fff" />
            <circle cx="60" cy="42" r="25" fill="#000" />
          </mask>
        </defs>
        <circle cx="46" cy="54" r="30" fill={`url(#${id}-g)`} mask={`url(#${id}-m)`} />
        <path d="M72 22c1 5 2 6 7 7-5 1-6 2-7 7-1-5-2-6-7-7 5-1 6-2 7-7z" fill="#B9A6F5" />
      </svg>
      <span
        className={cn(
          'font-heading text-xl font-bold tracking-wide',
          tone === 'light' ? 'text-white' : 'text-brand',
        )}
      >
        LUNO
      </span>
    </div>
  )
}
