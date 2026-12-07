import gsap from 'gsap';
import ScrollTrigger from 'gsap/ScrollTrigger';
import Lenis from 'lenis';

document.addEventListener('DOMContentLoaded', () => {
  gsap.registerPlugin(ScrollTrigger);

  const lenis = new Lenis();
  lenis.on('scroll', ScrollTrigger.update);
  gsap.ticker.add((time) => {
    lenis.raf(time * 1000);
  });
  gsap.ticker.lagSmoothing(0);
  window._lenis = lenis;

  const cardContainer = document.querySelector('.card-container');
  const stickyHeader = document.querySelector('.sticky-header h1');
  const cards = document.querySelectorAll('.card');
  const siteHeader = document.querySelector('.site-header h2');
  const siteSign = document.querySelector('.site-sign');
  const heroVideo = document.querySelector('.hero-video');
  const heroVideoEl = document.querySelector('.hero-video video');
  const heroHint = document.querySelector('.scroll-hint');

  let isGapAnimationCompleted = false;
  let isFlipAnimationCompleted = false;

  let mm;

  function initAnimations() {
    ScrollTrigger.getAll().forEach((trigger) => trigger.kill());
    if (mm) mm.revert();

    isGapAnimationCompleted = false;
    isFlipAnimationCompleted = false;

    // 首屏视频的滚动视差（每次初始化动画时都会重建）
    gsap.set([heroVideo, heroHint], { clearProps: 'all' });
    gsap.to(heroVideo, {
      scale: 1.12,
      opacity: 0.35,
      ease: 'none',
      scrollTrigger: {
        trigger: '.intro',
        start: 'top top',
        end: 'bottom top',
        scrub: true,
      },
    });
    gsap.to(heroHint, {
      opacity: 0,
      ease: 'none',
      scrollTrigger: {
        trigger: '.intro',
        start: 'top top',
        end: 'top top+=300',
        scrub: true,
      },
    });

    mm = gsap.matchMedia();

    mm.add('(max-width: 999px)', () => {
      gsap.set([stickyHeader, cardContainer, ...cards], { clearProps: 'all' });
      gsap.set(stickyHeader, { opacity: 1, y: 0 });
      return {};
    });

    mm.add('(min-width: 1000px)', () => {
      isGapAnimationCompleted = false;
      isFlipAnimationCompleted = false;

      gsap.set(stickyHeader, { y: 40, opacity: 0 });
      gsap.set(cardContainer, { width: '75%', gap: '0px' });
      gsap.set('#card-1', { borderRadius: '20px 0 0 20px' });
      gsap.set('#card-2', { borderRadius: '0px' });
      gsap.set('#card-3', { borderRadius: '0 20px 20px 0' });
      gsap.set(cards, { rotationY: 0, y: 0, rotationZ: 0 });

      ScrollTrigger.create({
        trigger: '.sticky',
        start: 'top top',
        end: `+=${window.innerHeight * 4}px`,
        scrub: 1,
        pin: true,
        pinSpacing: true,
        onUpdate: (self) => {
          const progress = self.progress;

          // 阶段 1（进度 0.1～0.25）：吸顶的大标题向上滑并淡入
          if (progress >= 0.1 && progress <= 0.25) {
            const headerProgress = gsap.utils.mapRange(0.1, 0.25, 0, 1, progress);
            const yValue = gsap.utils.mapRange(0, 1, 40, 0, headerProgress);
            const opacityValue = gsap.utils.mapRange(0, 1, 0, 1, headerProgress);
            gsap.set(stickyHeader, { y: yValue, opacity: opacityValue });
          } else if (progress > 0.25) {
            gsap.set(stickyHeader, { y: 0, opacity: 1 });
          } else {
            gsap.set(stickyHeader, { y: 40, opacity: 0 });
          }

          // 阶段 1（进度 0～0.25）：卡片容器宽度从 75% 收窄到 60%
          if (progress <= 0.25) {
            const widthPercentage = gsap.utils.mapRange(0, 0.25, 75, 60, progress);
            gsap.set(cardContainer, { width: `${widthPercentage}%` });
          } else {
            gsap.set(cardContainer, { width: '60%' });
          }

          // 阶段 2（进度 0.35）：三张卡片分开、出现间隙、圆角变圆
          if (progress >= 0.35 && !isGapAnimationCompleted) {
            gsap.to(cardContainer, {
              gap: '16px',
              duration: 0.5,
              ease: 'power3.out',
            });
            gsap.to('#card-1', {
              borderRadius: '20px',
              duration: 0.5,
              ease: 'power3.out',
            });
            gsap.to('#card-2', {
              borderRadius: '20px',
              duration: 0.5,
              ease: 'power3.out',
            });
            gsap.to('#card-3', {
              borderRadius: '20px',
              duration: 0.5,
              ease: 'power3.out',
            });
            isGapAnimationCompleted = true;
          } else if (progress < 0.35 && isGapAnimationCompleted) {
            gsap.to(cardContainer, {
              gap: '0px',
              duration: 0.5,
              ease: 'power3.out',
            });
            gsap.to('#card-1', {
              borderRadius: '20px 0 0 20px',
              duration: 0.5,
              ease: 'power3.out',
            });
            gsap.to('#card-2', {
              borderRadius: '0px',
              duration: 0.5,
              ease: 'power3.out',
            });
            gsap.to('#card-3', {
              borderRadius: '0 20px 20px 0',
              duration: 0.5,
              ease: 'power3.out',
            });
            isGapAnimationCompleted = false;
          }

          // 阶段 3（进度 0.7）：卡片翻面，左右两张向外张开
          if (progress >= 0.7 && !isFlipAnimationCompleted) {
            gsap.to(cards, {
              rotationY: 180,
              duration: 0.75,
              ease: 'power3.inOut',
              stagger: 0.1,
            });
            gsap.to(['#card-1', '#card-3'], {
              y: 30,
              rotationZ: (i) => [-15, 15][i],
              duration: 0.75,
              ease: 'power3.inOut',
            });
            isFlipAnimationCompleted = true;
          } else if (progress < 0.7 && isFlipAnimationCompleted) {
            gsap.to(cards, {
              rotationY: 0,
              duration: 0.75,
              ease: 'power3.inOut',
              stagger: -0.1,
            });
            gsap.to(['#card-1', '#card-3'], {
              y: 0,
              rotationZ: 0,
              duration: 0.75,
              ease: 'power3.inOut',
            });
            isFlipAnimationCompleted = false;
          }
        },
      });

      window._st = ScrollTrigger;

      return () => {};
    });
  }

  initAnimations();

  // 只播一次的入场动画：标题栏落下、视频缩放着出现、滚动提示淡入
  gsap.fromTo(siteHeader, { y: -32, opacity: 0 }, { y: 0, opacity: 1, duration: 0.9, ease: 'power3.out', delay: 0.1 });
  gsap.fromTo(siteSign, { x: -24, opacity: 0 }, { x: 0, opacity: 1, duration: 0.9, ease: 'power3.out', delay: 0.25 });
  gsap.fromTo(heroVideoEl, { scale: 1.18, opacity: 0 }, { scale: 1, opacity: 1, duration: 1.4, ease: 'power3.out' });
  gsap.fromTo(heroHint, { opacity: 0 }, { opacity: 1, duration: 0.8, delay: 1.1 });

  let resizeTimer;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      initAnimations();
    }, 250);
  });
});
