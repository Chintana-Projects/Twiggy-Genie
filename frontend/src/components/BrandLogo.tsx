
interface BrandLogoProps {
  size?: 'sm' | 'md' | 'lg'
  showTagline?: boolean
  inverted?: boolean
}

export function BrandLogo({
  size = 'md',
  showTagline = false,
  inverted = false,
}: BrandLogoProps) {
  const iconSize = size === 'sm' ? 34 : size === 'lg' ? 48 : 40

  return (
    <span
      className={`savorly-brand savorly-brand--${size}${inverted ? ' is-inverted' : ''}`}
    >
      <svg
        width={iconSize}
        height={iconSize}
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="savorly-brand-mark"
      >
        <rect
          width="36"
          height="36"
          rx="11"
          fill={inverted ? '#D6F36A' : '#202720'}
        />
        <path
          d="M11 23.5C11 17 16.5 11.5 24 11.5C24 18.5 18.5 24 11.5 24C11.3 24 11.15 23.85 11 23.5Z"
          fill={inverted ? '#172017' : '#D6F36A'}
        />
        <path
          d="M11.5 23.5C14.5 20.5 17.5 18 21.5 16"
          stroke={inverted ? '#D6F36A' : '#172017'}
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>

      <span className="savorly-brand-text">
        <strong className="twiggy-brand-name">Twiggy Genie</strong>
        {showTagline && (
          <small className="savorly-brand-tagline">
            Discover. Decide. Dine.
          </small>
        )}
      </span>
    </span>
  )
}
