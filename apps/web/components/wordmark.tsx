export function Wordmark() {
  return (
    <span className="inline-flex items-center gap-[0.36em] font-heading font-semibold tracking-[-0.045em] whitespace-nowrap">
      <span
        aria-hidden="true"
        className="relative inline-block h-[0.83em] w-[0.83em] -rotate-6"
      >
        <span className="absolute inset-0 translate-x-[-12%] translate-y-[8%] rounded-[16%] border-[0.055em] border-current opacity-50" />
        <span className="absolute inset-0 translate-x-[12%] translate-y-[-8%] rounded-[16%] border-[0.055em] border-current" />
      </span>
      Live Again
    </span>
  )
}
