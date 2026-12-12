#!/bin/sh
# 供 dsh-fish-house 的 git filter-branch --index-filter 使用
# 从所有历史提交中剔除体积大的构建产物/运行副本/备份视频/工具压缩包
git ls-files -z \
  | grep -zE '(^data/dist/|^runner/data/|^tools/realesrgan-ncnn-vulkan-.*|^tools/video-backup-|^tools/[^/]*\.(png|mp4)$|^data/plugin_data/astrbot_plugin_fish_house/_theme_backup/|^data/plugin_data/astrbot_plugin_fish_house/videos/|^data/plugin_data/astrbot_plugin_fish_house/themes/[^/]+/videos/)' \
  | xargs -0 -r git rm --cached --ignore-unmatch -q
exit 0
