/* User-authored announcement. Keep the original wording and paragraph order. */
(function(root){'use strict';
 const paragraphs=[
  '最初搭建这个网站，其实也是出于一时兴起。由于前期缺乏系统性的规划，目前网站仍存在整体框架不够清晰、内容较为杂乱、知识点覆盖不全、题库数量不足等诸多问题。',
  '因此，我计划在期末考试结束后，对网站进行一次系统性的整改与完善。未来，网站将不再局限于某一门课程的复习，而是逐步建设成为一个能够长期使用的医学知识库，方便大家在后续学习各系统疾病及临床课程时，随时回顾和查阅相关的基础医学知识。届时也会逐步完善知识点汇总、医学图谱、分类题库等内容。',
  '由于原局部解剖学网站的内容和结构较为混乱，目前已将其移除。「疾病的生物学基础」板块仍然保留，但现阶段题库的数量和覆盖范围都比较有限。其中，免疫学部分的内容相对完善，有相关复习和刷题需求的同学可以前往查看。',
  '网站目前仍处于建设阶段，难免存在一些疏漏与不足，也欢迎大家提出意见和建议。',
  '希望这个网站最终能够成为一个伴随大家医学学习过程、值得反复查阅的知识平台，而不仅仅是一个服务于期末考试的临时复习网站。',
  '最后，祝大家期末考试顺利！'
 ];
 function render(){return '<section class="author-notice" aria-labelledby="author-notice-title"><div class="author-notice-meta"><span>公告</span><time datetime="2026-12-07">2026.12.07</time></div><h2 id="author-notice-title">作者的话</h2><p>'+paragraphs[0]+'</p><details class="author-notice-full"><summary><span class="author-notice-more">展开全文</span><span class="author-notice-less">收起全文</span></summary><div class="author-notice-copy">'+paragraphs.slice(1).map(p=>'<p>'+p+'</p>').join('')+'</div></details><a class="author-notice-link" href="https://syrius-qihao.github.io/disease-biology-class/#module/immunology">进入免疫学复习 →</a></section>';}
 root.AuthorNotice={render,paragraphs,date:'2026-12-07'};
})(window);
