import { flushSync } from "react-dom";

interface ViewTransitionLike {
  ready: Promise<void>;
}

/**
 * Toggles light/dark theme with a fast radial View Transition ripple emanating
 * outward from the clicked Sun/Moon toggle button. Falls back cleanly when
 * View Transitions are unavailable or reduced motion is preferred.
 */
export function toggleThemeWithRadialRipple(
  triggerElement: HTMLElement | null,
  nextDark: boolean,
  applyThemeState: (dark: boolean) => void
): void {
  const doc = document as Document & {
    startViewTransition?: (updateCallback: () => void) => ViewTransitionLike;
  };
  const reducedMotion =
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const commitDomAndState = () => {
    flushSync(() => {
      document.documentElement.classList.toggle("dark-theme", nextDark);
      document.documentElement.style.colorScheme = nextDark ? "dark" : "light";
      applyThemeState(nextDark);
    });
  };

  if (typeof doc.startViewTransition !== "function" || reducedMotion) {
    commitDomAndState();
    return;
  }

  let originX = window.innerWidth - 48;
  let originY = 28;
  if (triggerElement) {
    const rect = triggerElement.getBoundingClientRect();
    originX = rect.left + rect.width / 2;
    originY = rect.top + rect.height / 2;
  }

  const endRadius = Math.hypot(
    Math.max(originX, window.innerWidth - originX),
    Math.max(originY, window.innerHeight - originY)
  );

  const transition = doc.startViewTransition(() => {
    commitDomAndState();
  });

  transition.ready
    .then(() => {
      document.documentElement.animate(
        {
          clipPath: [
            `circle(0px at ${originX}px ${originY}px)`,
            `circle(${endRadius}px at ${originX}px ${originY}px)`,
          ],
        },
        {
          duration: 420,
          easing: "cubic-bezier(0.22, 1, 0.36, 1)",
          pseudoElement: "::view-transition-new(root)",
        }
      );
    })
    .catch(() => {
      // Theme DOM state was already committed cleanly.
    });
}
