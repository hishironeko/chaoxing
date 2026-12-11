import React from 'react';
import { motion, useReducedMotion } from 'framer-motion';

// 动效参数遵循 frontend-dev 规范：smooth decel 缓动、GPU-only 属性、
// prefers-reduced-motion 时全部退化为静态渲染
export const EASE_OUT = [0.16, 1, 0.3, 1];

export const pageVariants = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.32, ease: EASE_OUT } },
};

export const staggerContainer = {
  hidden: {},
  show: { transition: { staggerChildren: 0.06 } },
};

export const staggerItem = {
  hidden: { opacity: 0, y: 8 },
  show: { opacity: 1, y: 0, transition: { duration: 0.32, ease: EASE_OUT } },
};

/** 页面级入场：淡入 + 轻微上移 */
export const PageFade = ({ children, className }) => {
  const reduced = useReducedMotion();
  if (reduced) {
    return <div className={className}>{children}</div>;
  }
  return (
    <motion.div
      className={className}
      variants={pageVariants}
      initial="hidden"
      animate="show"
    >
      {children}
    </motion.div>
  );
};

/** 子项按序入场容器：直接子节点需包 StaggerItem */
export const Stagger = ({ children, className, as = 'div' }) => {
  const reduced = useReducedMotion();
  const Tag = as === 'div' ? motion.div : motion.div;
  if (reduced) {
    return <div className={className}>{children}</div>;
  }
  return (
    <Tag className={className} variants={staggerContainer} initial="hidden" animate="show">
      {children}
    </Tag>
  );
};

export const StaggerItem = ({ children, className }) => {
  const reduced = useReducedMotion();
  if (reduced) {
    return <div className={className}>{children}</div>;
  }
  return (
    <motion.div className={className} variants={staggerItem}>
      {children}
    </motion.div>
  );
};
