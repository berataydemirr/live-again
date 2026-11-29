"use client"

import * as React from "react"

import { cn } from "@workspace/ui/lib/utils"

/* Koridor: iki ray üzerindeki kartlar ekranın gerisinden izleyiciye doğru gelir.
 * Perspektif tek başına iki animasyon gibi görünen etkiyi verir: kartın z değeri
 * büyüdükçe hem büyür hem de ekrandaki x konumu kaçış noktasından dışa kayar.
 *
 * 1. Derinlik görünen boyut olarak, geometrik verilir: her kart arkasındakinden
 *    sabit oranda büyüktür. Düz z aralığı eşit bölünürse yakındaki kartlar ayrılır.
 * 2. Raylar ilk bölümde hızla açılıp sonra sabitlenir (`fan` > 1); şerit merkezden
 *    düz bir bant olarak çıkar, bir kez kıvrılır, sonra çaprazda ilerler.
 * 3. Döngünün iki ucu da ekranda görünmez. Kart iç kenarı 50cqw'yi geçince ölür;
 *    `railBirth` negatif olduğu için yeni kart eksenin karşı tarafında doğar ve
 *    merkezi kapatır, bu yüzden belirme efekti gerekmez.
 *
 * Tüm uzunluklar `cqw` (kapsayıcı genişliğinin yüzdesi): koridor her boyutta
 * oranını korur. */

/** Koridor geometrisi. Tüm uzunluklar `cqw`. */
export type CorridorPath = {
  /** Projeksiyon gücü. Düşük değer daha geniş açılı, daha dramatik akış. @default 30 */
  perspective?: number
  /** Kart genişliği (dünya birimi). @default 18 */
  cardWidth?: number
  /** Kart yüksekliği (dünya birimi). @default 25 */
  cardHeight?: number
  /** Köşe yuvarlaklığı. @default 0.4 */
  cardRadius?: number
  /** Kartın doğduğu yerdeki ekran yüksekliği. @default 2.6 */
  birthHeight?: number
  /** Kartın çerçeveden çıkarkenki ekran yüksekliği. @default 46 */
  exitHeight?: number
  /** Doğumdaki yanal kayma; negatif değer merkezi kapalı tutar. @default -11 */
  railBirth?: number
  /** Raylar açıldıktan sonraki yanal kayma. @default 44 */
  railExit?: number
  /** Açılmanın ne kadar öne yığıldığı. >1 erken açılır sonra sabitlenir. @default 3.3 */
  fan?: number
  /** Doğumdaki Y dönüşü (derece). @default 6 */
  turnBirth?: number
  /** Çıkıştaki Y dönüşü (derece). @default 28 */
  turnExit?: number
  /** Eğriyi izleyen ara kare sayısı. @default 24 */
  stops?: number
}

const PATH: Required<CorridorPath> = {
  perspective: 30,
  cardWidth: 18,
  cardHeight: 25,
  cardRadius: 0.4,
  birthHeight: 2.6,
  exitHeight: 46,
  railBirth: -11,
  railExit: 44,
  fan: 3.3,
  turnBirth: 6,
  turnExit: 28,
  stops: 24,
}

/** Yolu bir kez örnekler; CSS ara kareleri gerçek eğriyi izler. */
function keyframes(dir: 1 | -1, name: string, p: Required<CorridorPath>) {
  const steps: string[] = []
  for (let s = 0; s <= p.stops; s++) {
    const u = s / p.stops
    // Görünen boyutta geometrik: ardışık kartlar sabit oranla büyür, şerit kopmaz
    const scale =
      (p.birthHeight / p.cardHeight) * Math.pow(p.exitHeight / p.birthHeight, u)
    const z = p.perspective * (1 - 1 / scale)
    const rail =
      p.railExit - (p.railExit - p.railBirth) * Math.pow(1 - u, p.fan)
    const turn = p.turnBirth + (p.turnExit - p.turnBirth) * u
    steps.push(
      `${(u * 100).toFixed(2)}%{transform:translate3d(${(dir * rail).toFixed(
        2
      )}cqw,0,${z.toFixed(2)}cqw) rotateY(${(-dir * turn).toFixed(2)}deg)}`
    )
  }
  return `@keyframes ${name}{${steps.join("")}}`
}

export type StreamImage = {
  src: string
  /** Koridor süs amaçlıdır (aria-hidden); yalnız başka kullanımda gerekir. */
  alt?: string
}

export type ImageStreamHeroProps = {
  /** Raylarda dönen görseller. İki ray aynı sırayı izler (aynalı akış). */
  images: StreamImage[]
  /** Her raydaki kart sayısı. Çok düşürülürse şeritte boşluk açılır. @default 9 */
  cards?: number
  /** Bir kartın koridoru baştan sona geçme süresi (sn). @default 18 */
  speed?: number
  /** Koridor ekseninin dikey konumu (yükseklik yüzdesi). @default 55 */
  axis?: number
  /** Geometri ayarları; varsayılanların üstüne yazılır. */
  path?: CorridorPath
  /** Koridorun üstünde gösterilecek içerik. */
  children?: React.ReactNode
  className?: string
}

export function ImageStreamHero({
  images,
  cards = 9,
  speed = 32,
  axis = 55,
  path,
  children,
  className,
  ...props
}: React.ComponentProps<"div"> & ImageStreamHeroProps) {
  const id = React.useId().replace(/[^a-zA-Z0-9]/g, "")
  const right = `ish-r-${id}`
  const left = `ish-l-${id}`
  const card = `ish-c-${id}`

  const p = React.useMemo(() => ({ ...PATH, ...path }), [path])

  const css = React.useMemo(
    () =>
      `${keyframes(1, right, p)}${keyframes(-1, left, p)}` +
      // Hareket azaltma tercihinde durdurulur: kartlar havada asılı, bütün bir kare kalır
      `@media(prefers-reduced-motion:reduce){.${card}{animation-play-state:paused}}`,
    [right, left, card, p]
  )

  return (
    <div
      className={cn("relative overflow-hidden", className)}
      {...props}
      style={{ containerType: "inline-size", ...props.style }}
    >
      <style>{css}</style>

      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          perspective: `${p.perspective}cqw`,
          perspectiveOrigin: `50% ${axis}%`,
        }}
      >
        <div
          className="absolute inset-0"
          style={{ transformStyle: "preserve-3d" }}
        >
          {[right, left].map((name) =>
            Array.from({ length: cards }, (_, i) => {
              // İki ray aynı sırayı izler; sol taraf her derinlikte sağı yansıtır
              const img = images[i % Math.max(images.length, 1)]
              return (
                <div
                  key={`${name}-${i}`}
                  className={cn(card, "absolute overflow-hidden")}
                  style={{
                    left: "50%",
                    top: `${axis}%`,
                    width: `${p.cardWidth}cqw`,
                    height: `${p.cardHeight}cqw`,
                    marginLeft: `${-p.cardWidth / 2}cqw`,
                    marginTop: `${-p.cardHeight / 2}cqw`,
                    borderRadius: `${p.cardRadius}cqw`,
                    animation: `${name} ${speed}s linear infinite`,
                    // Negatif gecikme kartı yolun ortasına koyar: ilk karede koridor dolu
                    animationDelay: `${-(i * speed) / cards}s`,
                    backfaceVisibility: "hidden",
                  }}
                >
                  {img ? (
                    <img
                      src={img.src}
                      alt={img.alt ?? ""}
                      // 3B dönüşümde tembel yükleme kartları ekran dışı sanıp yüklemiyor
                      loading="eager"
                      decoding="async"
                      className="h-full w-full object-cover"
                      draggable={false}
                    />
                  ) : null}
                </div>
              )
            })
          )}
        </div>
      </div>

      {children}
    </div>
  )
}

export default ImageStreamHero
