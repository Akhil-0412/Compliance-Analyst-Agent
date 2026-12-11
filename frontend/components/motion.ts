import type { Transition, Variants } from "framer-motion";

export const EASE = [0.22, 1, 0.36, 1] as const;
export const spring: Transition = { type: "spring", stiffness: 380, damping: 32, mass: 0.7 };

/** Page/state swap: content eases up and blurs in, leaves with a quick fade. */
export const stage: Variants = {
  initial: { opacity: 0, y: 14, filter: "blur(4px)" },
  animate: { opacity: 1, y: 0, filter: "blur(0px)", transition: { duration: 0.45, ease: EASE } },
  exit: { opacity: 0, y: -6, filter: "blur(2px)", transition: { duration: 0.18, ease: "easeIn" } },
};

/** Parent that staggers its `item` children. */
export const list = (stagger = 0.07, delay = 0.05): Variants => ({
  hidden: {},
  show: { transition: { staggerChildren: stagger, delayChildren: delay } },
});

export const item: Variants = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: EASE } },
};
