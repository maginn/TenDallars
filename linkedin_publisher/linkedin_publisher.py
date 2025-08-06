@app.route('/api/publish_video', methods=['POST'])
def api_publish_video():
    """API: 上传并发布视频"""
    try:
        # 检查是否有文件上传
        if 'video' not in request.files:
            return jsonify({'success': False, 'error': '未选择视频文件'})
        
        video_file = request.files['video']
        if video_file.filename == '':
            return jsonify({'success': False, 'error': '未选择视频文件'})
        
        # 获取其他参数
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        visibility = request.form.get('visibility', 'PUBLIC')
        
        # 保存临时文件
        import tempfile
        import os
        
        # 创建临时文件
        temp_dir = tempfile.gettempdir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        temp_filename = f"linkedin_video_{timestamp}_{video_file.filename}"
        temp_filepath = os.path.join(temp_dir, temp_filename)
        
        logger.info(f"保存临时视频文件到: {temp_filepath}")
        
        try:
            # 保存上传的文件
            video_file.save(temp_filepath)
            
            # 第一步：上传视频到LinkedIn
            upload_result = publisher.upload_video(temp_filepath, title)
            
            if not upload_result['success']:
                return jsonify(upload_result)
            
            video_urn = upload_result['video_urn']
            logger.info(f"视频上传成功，URN: {video_urn}")
            
            # 第二步：创建视频帖子
            post_result = publisher.publish_video_post(
                video_urn=video_urn,
                title=title,
                description=description,
                visibility=visibility
            )
            
            # 合并结果
            if post_result['success']:
                result = {
                    'success': True,
                    'post_id': post_result['post_id'],
                    'video_urn': video_urn,
                    'message': '视频上传并发布成功！'
                }
            else:
                result = {
                    'success': False,
                    'error': f"视频上传成功但发布失败: {post_result['error']}"
                }
            
        finally:
            # 清理临时文件
            try:
                if os.path.exists(temp_filepath):
                    os.remove(temp_filepath)
                    logger.info(f"已清理临时文件: {temp_filepath}")
            except Exception as e:
                logger.warning(f"清理临时文件失败: {e}")
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"视频发布过程中出错: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/video_status/<video_id>')
def api_video_status(video_id):
    """API: 检#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
LinkedIn自动发布文章服务
基于Flask和LinkedIn API实现自动发布功能
"""

import os
import json
import requests
from datetime import datetime
from flask import Flask, request, jsonify, render_template_string
from urllib.parse import urlencode
import logging
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# LinkedIn API配置
class LinkedInConfig:
    CLIENT_ID = os.getenv('LINKEDIN_CLIENT_ID', 'your_client_id')
    CLIENT_SECRET = os.getenv('LINKEDIN_CLIENT_SECRET', 'your_client_secret')
    REDIRECT_URI = os.getenv('LINKEDIN_REDIRECT_URI', 'http://localhost:5000/callback')
    # 使用新的OpenID Connect权限范围
    SCOPE = 'openid profile email w_member_social'
    
    # API端点
    AUTH_URL = 'https://www.linkedin.com/oauth/v2/authorization'
    TOKEN_URL = 'https://www.linkedin.com/oauth/v2/accessToken'
    API_BASE = 'https://api.linkedin.com/v2'

class LinkedInPublisher:
    def __init__(self):
        self.access_token = None
        self.person_urn = None
    
    def get_auth_url(self):
        """获取LinkedIn授权URL"""
        params = {
            'response_type': 'code',
            'client_id': LinkedInConfig.CLIENT_ID,
            'redirect_uri': LinkedInConfig.REDIRECT_URI,
            'scope': LinkedInConfig.SCOPE,
            'state': 'random_state_string'
        }
        return f"{LinkedInConfig.AUTH_URL}?{urlencode(params)}"
    
    def exchange_code_for_token(self, code):
        """使用授权码换取访问令牌"""
        data = {
            'grant_type': 'authorization_code',
            'code': code,
            'redirect_uri': LinkedInConfig.REDIRECT_URI,
            'client_id': LinkedInConfig.CLIENT_ID,
            'client_secret': LinkedInConfig.CLIENT_SECRET
        }
        
        headers = {
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        
        try:
            response = requests.post(LinkedInConfig.TOKEN_URL, data=data, headers=headers)
            logger.info(f"Token exchange response status: {response.status_code}")
            logger.info(f"Token exchange response: {response.text}")
            
            if response.status_code == 200:
                token_data = response.json()
                self.access_token = token_data['access_token']
                logger.info("成功获取访问令牌")
                
                # 立即获取用户资料
                if self.get_user_profile():
                    return True
                else:
                    logger.error("获取访问令牌成功但无法获取用户资料")
                    return False
            else:
                logger.error(f"获取访问令牌失败: {response.status_code} - {response.text}")
                return False
        except Exception as e:
            logger.error(f"Token exchange出现异常: {str(e)}")
            return False
    
    def get_user_profile(self):
        """获取用户资料信息"""
        if not self.access_token:
            logger.error("无访问令牌，无法获取用户资料")
            return None
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        # 使用OpenID Connect的userinfo端点或v2/people/~端点
        urls_to_try = [
            f"{LinkedInConfig.API_BASE}/userinfo",  # OpenID Connect endpoint
            f"{LinkedInConfig.API_BASE}/people/~",   # 传统v2端点
            f"{LinkedInConfig.API_BASE}/me"          # 简化端点
        ]
        
        for url in urls_to_try:
            try:
                logger.info(f"尝试获取用户资料: {url}")
                response = requests.get(url, headers=headers)
                logger.info(f"用户资料响应状态: {response.status_code}")
                logger.info(f"用户资料响应内容: {response.text}")
                
                if response.status_code == 200:
                    profile = response.json()
                    
                    # 根据不同的端点获取用户ID
                    user_id = None
                    if 'sub' in profile:  # OpenID Connect
                        user_id = profile['sub']
                    elif 'id' in profile:  # 传统API
                        user_id = profile['id']
                    
                    if user_id:
                        self.person_urn = f"urn:li:person:{user_id}"
                        logger.info(f"成功获取用户资料，用户ID: {user_id}")
                        logger.info(f"Person URN: {self.person_urn}")
                        return profile
                    else:
                        logger.error(f"响应中找不到用户ID: {profile}")
                        
                elif response.status_code == 403:
                    logger.error(f"权限不足，无法访问 {url}: {response.text}")
                    continue
                else:
                    logger.error(f"获取用户资料失败 {url}: {response.status_code} - {response.text}")
                    continue
                    
            except Exception as e:
                logger.error(f"获取用户资料时出现异常 {url}: {str(e)}")
                continue
        
        logger.error("所有用户资料端点都失败了")
        return None
    
    def publish_article(self, title, content, visibility='PUBLIC'):
        """发布文章到LinkedIn"""
        if not self.access_token or not self.person_urn:
            return {'success': False, 'error': '未认证或缺少用户信息'}
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json',
            'X-Restli-Protocol-Version': '2.0.0'
        }
        
        # 添加时间戳和随机标识符以避免重复检测
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        import uuid
        post_id = str(uuid.uuid4())[:8]
        
        # 在内容末尾添加唯一标识符（用户不可见的方式）
        unique_content = f"{title}\n\n{content}\n\n#Posted_{timestamp.replace(' ', '_').replace(':', '').replace('-', '')}"
        
        # 构建文章数据
        post_data = {
            'author': self.person_urn,
            'lifecycleState': 'PUBLISHED',
            'specificContent': {
                'com.linkedin.ugc.ShareContent': {
                    'shareCommentary': {
                        'text': unique_content
                    },
                    'shareMediaCategory': 'NONE'
                }
            },
            'visibility': {
                'com.linkedin.ugc.MemberNetworkVisibility': visibility
            }
        }
        
        url = f"{LinkedInConfig.API_BASE}/ugcPosts"
        
        try:
            logger.info(f"发布文章请求数据: {json.dumps(post_data, indent=2)}")
            response = requests.post(url, headers=headers, json=post_data)
            logger.info(f"发布文章响应状态: {response.status_code}")
            logger.info(f"发布文章响应内容: {response.text}")
            
            if response.status_code == 201:
                logger.info("文章发布成功")
                return {'success': True, 'post_id': response.json().get('id')}
            elif response.status_code == 422:
                # 处理重复内容错误
                error_data = response.json()
                if 'DUPLICATE_POST' in response.text:
                    # 尝试添加更多唯一性内容
                    import random
                    random_suffix = random.randint(1000, 9999)
                    retry_content = f"{title}\n\n{content}\n\n发布时间: {timestamp} #{random_suffix}"
                    
                    retry_post_data = {
                        'author': self.person_urn,
                        'lifecycleState': 'PUBLISHED',
                        'specificContent': {
                            'com.linkedin.ugc.ShareContent': {
                                'shareCommentary': {
                                    'text': retry_content
                                },
                                'shareMediaCategory': 'NONE'
                            }
                        },
                        'visibility': {
                            'com.linkedin.ugc.MemberNetworkVisibility': visibility
                        }
                    }
                    
                    logger.info("检测到重复内容，尝试重新发布...")
                    retry_response = requests.post(url, headers=headers, json=retry_post_data)
                    
                    if retry_response.status_code == 201:
                        logger.info("重试发布成功")
                        return {'success': True, 'post_id': retry_response.json().get('id')}
                    else:
                        return {
                            'success': False, 
                            'error': f"重复内容检测。原始错误: {error_data.get('message', '未知错误')}"
                        }
                else:
                    return {'success': False, 'error': f"HTTP {response.status_code}: {response.text}"}
            else:
                logger.error(f"文章发布失败: {response.status_code} - {response.text}")
                return {'success': False, 'error': f"HTTP {response.status_code}: {response.text}"}
        except Exception as e:
            logger.error(f"发布文章时出现异常: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def upload_video(self, video_file_path, video_title=""):
        """上传视频到LinkedIn并获取视频URN"""
        if not self.access_token or not self.person_urn:
            return {'success': False, 'error': '未认证或缺少用户信息'}
        
        import os
        if not os.path.exists(video_file_path):
            return {'success': False, 'error': '视频文件不存在'}
        
        file_size = os.path.getsize(video_file_path)
        if file_size > 200 * 1024 * 1024:  # 200MB限制
            return {'success': False, 'error': '视频文件大小不能超过200MB'}
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        # 第一步：注册视频上传
        register_data = {
            'registerUploadRequest': {
                'recipes': ['urn:li:digitalmediaRecipe:feedshare-video'],
                'owner': self.person_urn,
                'serviceRelationships': [
                    {
                        'relationshipType': 'OWNER',
                        'identifier': 'urn:li:userGeneratedContent'
                    }
                ]
            }
        }
        
        try:
            logger.info(f"开始注册视频上传，文件大小: {file_size} bytes")
            register_url = f"{LinkedInConfig.API_BASE}/assets?action=registerUpload"
            register_response = requests.post(register_url, headers=headers, json=register_data)
            
            logger.info(f"注册视频上传响应状态: {register_response.status_code}")
            logger.info(f"注册视频上传响应内容: {register_response.text}")
            
            if register_response.status_code != 200:
                return {'success': False, 'error': f'视频上传注册失败: {register_response.text}'}
            
            register_result = register_response.json()
            asset_id = register_result['value']['asset']
            upload_mechanism = register_result['value']['uploadMechanism']
            upload_url = upload_mechanism['com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest']['uploadUrl']
            
            logger.info(f"获取到asset ID: {asset_id}")
            logger.info(f"上传URL: {upload_url}")
            
            # 第二步：上传视频文件
            with open(video_file_path, 'rb') as video_file:
                upload_headers = {
                    'Authorization': f'Bearer {self.access_token}'
                }
                
                logger.info("开始上传视频文件...")
                upload_response = requests.post(upload_url, headers=upload_headers, data=video_file)
                
                logger.info(f"视频文件上传响应状态: {upload_response.status_code}")
                logger.info(f"视频文件上传响应内容: {upload_response.text}")
                
                if upload_response.status_code not in [200, 201]:
                    return {'success': False, 'error': f'视频文件上传失败: {upload_response.text}'}
            
            logger.info("视频上传成功")
            return {
                'success': True, 
                'asset_id': asset_id,
                'video_urn': asset_id
            }
            
        except Exception as e:
            logger.error(f"视频上传过程中出现异常: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def publish_video_post(self, video_urn, title="", description="", visibility='PUBLIC'):
        """发布视频动态"""
        if not self.access_token or not self.person_urn:
            return {'success': False, 'error': '未认证或缺少用户信息'}
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json',
            'X-Restli-Protocol-Version': '2.0.0'
        }
        
        # 添加时间戳以避免重复检测
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 构建视频帖子内容
        post_text = ""
        if title:
            post_text += f"{title}\n\n"
        if description:
            post_text += f"{description}\n\n"
        post_text += f"发布于: {timestamp}"
        
        # 构建视频帖子数据
        post_data = {
            'author': self.person_urn,
            'lifecycleState': 'PUBLISHED',
            'specificContent': {
                'com.linkedin.ugc.ShareContent': {
                    'shareCommentary': {
                        'text': post_text
                    },
                    'shareMediaCategory': 'VIDEO',
                    'media': [
                        {
                            'status': 'READY',
                            'description': {
                                'text': description or title or '视频分享'
                            },
                            'media': video_urn,
                            'title': {
                                'text': title or '视频分享'
                            }
                        }
                    ]
                }
            },
            'visibility': {
                'com.linkedin.ugc.MemberNetworkVisibility': visibility
            }
        }
        
        url = f"{LinkedInConfig.API_BASE}/ugcPosts"
        
        try:
            logger.info(f"发布视频帖子请求数据: {json.dumps(post_data, indent=2)}")
            response = requests.post(url, headers=headers, json=post_data)
            logger.info(f"发布视频帖子响应状态: {response.status_code}")
            logger.info(f"发布视频帖子响应内容: {response.text}")
            
            if response.status_code == 201:
                logger.info("视频帖子发布成功")
                return {'success': True, 'post_id': response.json().get('id')}
            else:
                logger.error(f"视频帖子发布失败: {response.status_code} - {response.text}")
                return {'success': False, 'error': f"HTTP {response.status_code}: {response.text}"}
        except Exception as e:
            logger.error(f"发布视频帖子时出现异常: {str(e)}")
            return {'success': False, 'error': str(e)}
        """发布简单文本动态"""
        if not self.access_token or not self.person_urn:
            return {'success': False, 'error': '未认证或缺少用户信息'}
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json',
            'X-Restli-Protocol-Version': '2.0.0'
        }
        
        # 添加时间戳以避免重复检测
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        unique_text = f"{text}\n\n发布于: {timestamp}"
        
        post_data = {
            'author': self.person_urn,
            'lifecycleState': 'PUBLISHED',
            'specificContent': {
                'com.linkedin.ugc.ShareContent': {
                    'shareCommentary': {
                        'text': unique_text
                    },
                    'shareMediaCategory': 'NONE'
                }
            },
            'visibility': {
                'com.linkedin.ugc.MemberNetworkVisibility': visibility
            }
        }
        
        url = f"{LinkedInConfig.API_BASE}/ugcPosts"
        
        try:
            response = requests.post(url, headers=headers, json=post_data)
            logger.info(f"发布动态响应状态: {response.status_code}")
            logger.info(f"发布动态响应内容: {response.text}")
            
            if response.status_code == 201:
                logger.info("动态发布成功")
                return {'success': True, 'post_id': response.json().get('id')}
            elif response.status_code == 422 and 'DUPLICATE_POST' in response.text:
                # 处理重复内容，添加随机数
                import random
                random_suffix = random.randint(1000, 9999)
                retry_text = f"{text}\n\n发布于: {timestamp} #{random_suffix}"
                
                retry_post_data = {
                    'author': self.person_urn,
                    'lifecycleState': 'PUBLISHED',
                    'specificContent': {
                        'com.linkedin.ugc.ShareContent': {
                            'shareCommentary': {
                                'text': retry_text
                            },
                            'shareMediaCategory': 'NONE'
                        }
                    },
                    'visibility': {
                        'com.linkedin.ugc.MemberNetworkVisibility': visibility
                    }
                }
                
                logger.info("检测到重复动态，尝试重新发布...")
                retry_response = requests.post(url, headers=headers, json=retry_post_data)
                
                if retry_response.status_code == 201:
                    logger.info("重试发布动态成功")
                    return {'success': True, 'post_id': retry_response.json().get('id')}
                else:
                    return {'success': False, 'error': '内容重复，请修改后重试'}
            else:
                logger.error(f"动态发布失败: {response.status_code} - {response.text}")
                return {'success': False, 'error': f"HTTP {response.status_code}: {response.text}"}
        except Exception as e:
            logger.error(f"发布动态时出现异常: {str(e)}")
            return {'success': False, 'error': str(e)}

# 全局LinkedIn发布器实例
publisher = LinkedInPublisher()

# 网页模板
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="zh">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>LinkedIn自动发布服务</title>
    <style>
        body { 
            font-family: Arial, sans-serif; 
            max-width: 800px; 
            margin: 50px auto; 
            padding: 20px; 
            background-color: #f5f5f5; 
        }
        .container { 
            background-color: white; 
            padding: 30px; 
            border-radius: 10px; 
            box-shadow: 0 2px 10px rgba(0,0,0,0.1); 
        }
        .form-group { 
            margin-bottom: 20px; 
        }
        label { 
            display: block; 
            margin-bottom: 5px; 
            font-weight: bold; 
        }
        input, textarea, select { 
            width: 100%; 
            padding: 10px; 
            border: 1px solid #ddd; 
            border-radius: 5px; 
            font-size: 16px; 
        }
        input[type="file"] {
            padding: 8px;
            border: 2px dashed #ddd;
            background-color: #f9f9f9;
        }
        input[type="file"]:hover {
            border-color: #0077b5;
            background-color: #f0f8ff;
        }
        input[type="radio"] {
            width: auto;
            margin-right: 8px;
        }
        textarea { 
            height: 150px; 
            resize: vertical; 
        }
        button { 
            background-color: #0077b5; 
            color: white; 
            padding: 12px 30px; 
            border: none; 
            border-radius: 5px; 
            cursor: pointer; 
            font-size: 16px; 
            margin-right: 10px; 
        }
        button:hover { 
            background-color: #005885; 
        }
        button:disabled {
            background-color: #ccc;
            cursor: not-allowed;
        }
        .auth-button { 
            background-color: #0077b5; 
            color: white; 
            text-decoration: none; 
            padding: 12px 30px; 
            border-radius: 5px; 
            display: inline-block; 
        }
        .status { 
            padding: 15px; 
            margin: 20px 0; 
            border-radius: 5px; 
        }
        .status.success { 
            background-color: #d4edda; 
            border: 1px solid #c3e6cb; 
            color: #155724; 
        }
        .status.error { 
            background-color: #f8d7da; 
            border: 1px solid #f5c6cb; 
            color: #721c24; 
        }
        .status.info { 
            background-color: #d1ecf1; 
            border: 1px solid #bee5eb; 
            color: #0c5460; 
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>LinkedIn自动发布服务</h1>
        
        {% if not authenticated %}
        <div class="status info">
            <p>请先进行LinkedIn授权认证：</p>
            <a href="{{ auth_url }}" class="auth-button">LinkedIn授权登录</a>
        </div>
        {% else %}
        <div class="status success">
            <p>已成功认证LinkedIn账户！</p>
        </div>
        
        <!-- 内容类型选择器 -->
        <div class="form-group">
            <label>选择发布内容类型：</label>
            <div style="margin: 15px 0;">
                <input type="radio" id="contentTypeText" name="contentType" value="text" checked>
                <label for="contentTypeText" style="display: inline; margin-left: 8px; margin-right: 20px;">📝 文本/文章</label>
                
                <input type="radio" id="contentTypeVideo" name="contentType" value="video">
                <label for="contentTypeVideo" style="display: inline; margin-left: 8px;">🎥 视频</label>
            </div>
        </div>

        <!-- 文本/文章发布区域 -->
        <div id="textContent">
            <h2>发布文章</h2>
            <form id="articleForm">
                <div class="form-group">
                    <label for="title">文章标题:</label>
                    <input type="text" id="title" name="title" required>
                </div>
                
                <div class="form-group">
                    <label for="content">文章内容:</label>
                    <textarea id="content" name="content" required></textarea>
                </div>
                
                <div class="form-group">
                    <label for="visibility">可见性:</label>
                    <select id="visibility" name="visibility">
                        <option value="PUBLIC">公开</option>
                        <option value="CONNECTIONS">仅联系人</option>
                    </select>
                </div>
                
                <div class="form-group">
                    <label>
                        <input type="checkbox" id="addTimestamp" name="addTimestamp" checked>
                        自动添加时间戳（避免重复内容检测）
                    </label>
                </div>
                
                <button type="submit">发布文章</button>
            </form>
            
            <h2>发布简单动态</h2>
            <form id="postForm">
                <div class="form-group">
                    <label for="postText">动态内容:</label>
                    <textarea id="postText" name="text" required></textarea>
                </div>
                
                <div class="form-group">
                    <label for="postVisibility">可见性:</label>
                    <select id="postVisibility" name="visibility">
                        <option value="PUBLIC">公开</option>
                        <option value="CONNECTIONS">仅联系人</option>
                    </select>
                </div>
                
                <div class="form-group">
                    <label>
                        <input type="checkbox" id="addPostTimestamp" name="addTimestamp" checked>
                        自动添加时间戳（避免重复内容检测）
                    </label>
                </div>
                
                <button type="submit">发布动态</button>
            </form>
        </div>

        <!-- 视频发布区域 -->
        <div id="videoContent" style="display: none;">
            <h2>发布视频</h2>
            <form id="videoForm" enctype="multipart/form-data">
                <div class="form-group">
                    <label for="videoFile">选择视频文件:</label>
                    <input type="file" id="videoFile" name="video" accept="video/*" required>
                    <small style="color: #666; display: block; margin-top: 5px;">
                        支持的格式: MP4, MOV, AVI 等，文件大小不超过200MB
                    </small>
                </div>
                
                <div class="form-group">
                    <label for="videoTitle">视频标题:</label>
                    <input type="text" id="videoTitle" name="title" placeholder="为您的视频添加标题...">
                </div>
                
                <div class="form-group">
                    <label for="videoDescription">视频描述:</label>
                    <textarea id="videoDescription" name="description" placeholder="描述您的视频内容..." rows="4"></textarea>
                </div>
                
                <div class="form-group">
                    <label for="videoVisibility">可见性:</label>
                    <select id="videoVisibility" name="visibility">
                        <option value="PUBLIC">公开</option>
                        <option value="CONNECTIONS">仅联系人</option>
                    </select>
                </div>
                
                <button type="submit" id="uploadVideoBtn">🎥 上传并发布视频</button>
            </form>
            
            <!-- 上传进度 -->
            <div id="uploadProgress" style="display: none;">
                <div class="status info">
                    <h4>上传进度</h4>
                    <div style="background-color: #f0f0f0; border-radius: 10px; overflow: hidden; margin: 10px 0;">
                        <div id="progressBar" style="width: 0%; height: 20px; background-color: #0077b5; transition: width 0.3s ease;"></div>
                    </div>
                    <p id="progressText">准备上传...</p>
                </div>
            </div>
        </div>
        
        <div class="status info">
            <h4>💡 使用提示</h4>
            <ul>
                <li><strong>文本内容：</strong>LinkedIn会检测重复内容，相同内容无法多次发布</li>
                <li><strong>视频上传：</strong>支持MP4、MOV等格式，文件大小限制200MB</li>
                <li><strong>上传时间：</strong>视频上传可能需要几分钟，请耐心等待</li>
                <li><strong>发布频率：</strong>发布频率过高可能会被LinkedIn限制</li>
                <li><strong>内容质量：</strong>确保内容符合LinkedIn社区准则</li>
            </ul>
        </div>
        {% endif %}
        
        <div id="result"></div>
    </div>

    <script>
        // 内容类型切换
        document.querySelectorAll('input[name="contentType"]').forEach(radio => {
            radio.addEventListener('change', function() {
                const textContent = document.getElementById('textContent');
                const videoContent = document.getElementById('videoContent');
                
                if (this.value === 'text') {
                    textContent.style.display = 'block';
                    videoContent.style.display = 'none';
                } else if (this.value === 'video') {
                    textContent.style.display = 'none';
                    videoContent.style.display = 'block';
                }
            });
        });

        // 发布文章
        document.getElementById('articleForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const formData = new FormData(e.target);
            const data = Object.fromEntries(formData.entries());
            
            // 处理时间戳选项
            data.addTimestamp = document.getElementById('addTimestamp').checked;
            
            try {
                const response = await fetch('/api/publish_article', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(data)
                });
                
                const result = await response.json();
                displayResult(result);
            } catch (error) {
                displayResult({success: false, error: '请求失败'});
            }
        });
        
        // 发布动态
        document.getElementById('postForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const formData = new FormData(e.target);
            const data = Object.fromEntries(formData.entries());
            
            // 处理时间戳选项
            data.addTimestamp = document.getElementById('addPostTimestamp').checked;
            
            try {
                const response = await fetch('/api/publish_post', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(data)
                });
                
                const result = await response.json();
                displayResult(result);
            } catch (error) {
                displayResult({success: false, error: '请求失败'});
            }
        });

        // 发布视频
        document.getElementById('videoForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const formData = new FormData(e.target);
            const videoFile = document.getElementById('videoFile').files[0];
            
            if (!videoFile) {
                displayResult({success: false, error: '请选择视频文件'});
                return;
            }

            // 检查文件大小
            if (videoFile.size > 200 * 1024 * 1024) {
                displayResult({success: false, error: '视频文件大小不能超过200MB'});
                return;
            }

            // 显示上传进度
            const uploadProgress = document.getElementById('uploadProgress');
            const progressBar = document.getElementById('progressBar');
            const progressText = document.getElementById('progressText');
            const uploadBtn = document.getElementById('uploadVideoBtn');
            
            uploadProgress.style.display = 'block';
            uploadBtn.disabled = true;
            uploadBtn.textContent = '上传中...';
            
            try {
                // 模拟上传进度
                let progress = 0;
                const progressInterval = setInterval(() => {
                    progress += Math.random() * 15;
                    if (progress > 90) progress = 90;
                    progressBar.style.width = progress + '%';
                    progressText.textContent = `上传中... ${Math.round(progress)}%`;
                }, 500);

                const response = await fetch('/api/publish_video', {
                    method: 'POST',
                    body: formData
                });
                
                clearInterval(progressInterval);
                progressBar.style.width = '100%';
                progressText.textContent = '处理中...';
                
                const result = await response.json();
                
                uploadProgress.style.display = 'none';
                uploadBtn.disabled = false;
                uploadBtn.textContent = '🎥 上传并发布视频';
                
                displayResult(result);
                
                if (result.success) {
                    // 清空表单
                    document.getElementById('videoForm').reset();
                }
                
            } catch (error) {
                uploadProgress.style.display = 'none';
                uploadBtn.disabled = false;
                uploadBtn.textContent = '🎥 上传并发布视频';
                displayResult({success: false, error: '上传失败: ' + error.message});
            }
        });

        // 文件选择时的验证
        document.getElementById('videoFile').addEventListener('change', function(e) {
            const file = e.target.files[0];
            if (file) {
                const fileSize = (file.size / 1024 / 1024).toFixed(2);
                const fileName = file.name;
                
                if (file.size > 200 * 1024 * 1024) {
                    alert(`文件太大！${fileName} (${fileSize}MB) 超过了200MB限制`);
                    e.target.value = '';
                    return;
                }
                
                // 检查文件类型
                const allowedTypes = ['video/mp4', 'video/mov', 'video/avi', 'video/quicktime', 'video/x-msvideo'];
                if (!allowedTypes.includes(file.type)) {
                    alert('不支持的文件格式！请选择MP4、MOV、AVI等视频文件');
                    e.target.value = '';
                    return;
                }
                
                console.log(`选择了视频文件: ${fileName} (${fileSize}MB)`);
            }
        });
        
        function displayResult(result) {
            const resultDiv = document.getElementById('result');
            if (result.success) {
                let successMsg = '✅ 发布成功！';
                if (result.post_id) {
                    successMsg += ' 帖子ID: ' + result.post_id;
                }
                if (result.video_urn) {
                    successMsg += ' 视频已上传';
                }
                resultDiv.innerHTML = '<div class="status success">' + successMsg + '</div>';
            } else {
                let errorMsg = result.error || '未知错误';
                if (errorMsg.includes('DUPLICATE_POST') || errorMsg.includes('重复')) {
                    errorMsg = '❌ 内容重复检测：请稍作修改后重新发布，或等待一段时间后再试';
                }
                resultDiv.innerHTML = '<div class="status error">发布失败: ' + errorMsg + '</div>';
            }
            
            // 滚动到结果区域
            resultDiv.scrollIntoView({ behavior: 'smooth' });
        }
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    """主页"""
    authenticated = publisher.access_token is not None
    has_person_urn = publisher.person_urn is not None
    auth_url = publisher.get_auth_url()
    
    return render_template_string(HTML_TEMPLATE, 
                                authenticated=authenticated,
                                has_person_urn=has_person_urn,
                                auth_url=auth_url)

@app.route('/callback')
def callback():
    """LinkedIn OAuth回调"""
    code = request.args.get('code')
    error = request.args.get('error')
    error_description = request.args.get('error_description')
    
    if error:
        logger.error(f"OAuth认证错误: {error} - {error_description}")
        return f"""
        <h2>认证失败</h2>
        <p>错误: {error}</p>
        <p>描述: {error_description}</p>
        <p><a href='/'>返回主页</a></p>
        """
    
    if code:
        logger.info(f"收到授权码: {code[:10]}...")
        if publisher.exchange_code_for_token(code):
            return """
            <h2>认证成功！</h2>
            <p>您已成功连接到LinkedIn账户</p>
            <p><a href='/'>返回主页开始发布内容</a></p>
            <script>setTimeout(function(){ window.location.href = '/'; }, 3000);</script>
            """
        else:
            return """
            <h2>认证失败</h2>
            <p>无法获取访问令牌，请检查应用配置</p>
            <p><a href='/'>返回主页</a> | <a href='/debug'>查看调试信息</a></p>
            """
    else:
        return """
        <h2>认证失败</h2>
        <p>缺少授权码</p>
        <p><a href='/'>返回主页</a></p>
        """

@app.route('/api/publish_article', methods=['POST'])
def api_publish_article():
    """API: 发布文章"""
    try:
        data = request.json
        title = data.get('title', '').strip()
        content = data.get('content', '').strip()
        visibility = data.get('visibility', 'PUBLIC')
        add_timestamp = data.get('addTimestamp', True)
        
        if not title or not content:
            return jsonify({'success': False, 'error': '标题和内容不能为空'})
        
        # 如果用户选择不添加时间戳，则使用原始内容
        if not add_timestamp:
            # 直接发布原始内容，但添加UUID避免重复
            import uuid
            unique_id = str(uuid.uuid4())[:8]
            final_content = f"{content} #{unique_id}"
            
            # 临时修改发布方法
            original_method = publisher.publish_article
            def publish_without_timestamp(title, content, visibility):
                if not publisher.access_token or not publisher.person_urn:
                    return {'success': False, 'error': '未认证或缺少用户信息'}
                
                headers = {
                    'Authorization': f'Bearer {publisher.access_token}',
                    'Content-Type': 'application/json',
                    'X-Restli-Protocol-Version': '2.0.0'
                }
                
                post_data = {
                    'author': publisher.person_urn,
                    'lifecycleState': 'PUBLISHED',
                    'specificContent': {
                        'com.linkedin.ugc.ShareContent': {
                            'shareCommentary': {
                                'text': f"{title}\n\n{final_content}"
                            },
                            'shareMediaCategory': 'NONE'
                        }
                    },
                    'visibility': {
                        'com.linkedin.ugc.MemberNetworkVisibility': visibility
                    }
                }
                
                url = f"{LinkedInConfig.API_BASE}/ugcPosts"
                response = requests.post(url, headers=headers, json=post_data)
                
                if response.status_code == 201:
                    return {'success': True, 'post_id': response.json().get('id')}
                else:
                    return {'success': False, 'error': f"HTTP {response.status_code}: {response.text}"}
            
            result = publish_without_timestamp(title, content, visibility)
        else:
            result = publisher.publish_article(title, content, visibility)
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"发布文章时出错: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/publish_post', methods=['POST'])
def api_publish_post():
    """API: 发布简单动态"""
    try:
        data = request.json
        text = data.get('text', '').strip()
        visibility = data.get('visibility', 'PUBLIC')
        add_timestamp = data.get('addTimestamp', True)
        
        if not text:
            return jsonify({'success': False, 'error': '动态内容不能为空'})
        
        # 如果用户选择不添加时间戳
        if not add_timestamp:
            import uuid
            unique_id = str(uuid.uuid4())[:8]
            final_text = f"{text} #{unique_id}"
            
            # 直接发布
            if not publisher.access_token or not publisher.person_urn:
                return jsonify({'success': False, 'error': '未认证或缺少用户信息'})
            
            headers = {
                'Authorization': f'Bearer {publisher.access_token}',
                'Content-Type': 'application/json',
                'X-Restli-Protocol-Version': '2.0.0'
            }
            
            post_data = {
                'author': publisher.person_urn,
                'lifecycleState': 'PUBLISHED',
                'specificContent': {
                    'com.linkedin.ugc.ShareContent': {
                        'shareCommentary': {
                            'text': final_text
                        },
                        'shareMediaCategory': 'NONE'
                    }
                },
                'visibility': {
                    'com.linkedin.ugc.MemberNetworkVisibility': visibility
                }
            }
            
            url = f"{LinkedInConfig.API_BASE}/ugcPosts"
            response = requests.post(url, headers=headers, json=post_data)
            
            if response.status_code == 201:
                result = {'success': True, 'post_id': response.json().get('id')}
            else:
                result = {'success': False, 'error': f"HTTP {response.status_code}: {response.text}"}
        else:
            result = publisher.publish_simple_post(text, visibility)
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"发布动态时出错: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/status')
def api_status():
    """API: 获取认证状态"""
    return jsonify({
        'authenticated': publisher.access_token is not None,
        'has_person_urn': publisher.person_urn is not None,
        'access_token_preview': publisher.access_token[:20] + "..." if publisher.access_token else None,
        'person_urn': publisher.person_urn,
        'auth_url': publisher.get_auth_url() if publisher.access_token is None else None
    })

@app.route('/api/video_status/<video_id>')
def api_video_status(video_id):
    """API: 检查视频处理状态"""
    try:
        if not publisher.access_token:
            return jsonify({'success': False, 'error': '未认证'})
        
        headers = {
            'Authorization': f'Bearer {publisher.access_token}',
            'Content-Type': 'application/json'
        }
        
        # 检查视频资产状态
        url = f"{LinkedInConfig.API_BASE}/assets/{video_id}"
        response = requests.get(url, headers=headers)
        
        if response.status_code == 200:
            asset_data = response.json()
            return jsonify({
                'success': True,
                'status': asset_data.get('status', 'UNKNOWN'),
                'data': asset_data
            })
        else:
            return jsonify({
                'success': False,
                'error': f'无法获取视频状态: {response.text}'
            })
            
    except Exception as e:
        logger.error(f"检查视频状态时出错: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})

@app.route('/test_permissions')
def test_permissions():
    """测试当前权限"""
    if not publisher.access_token:
        return jsonify({'error': '未认证'})
    
    headers = {
        'Authorization': f'Bearer {publisher.access_token}',
        'Content-Type': 'application/json'
    }
    
    test_results = {}
    
    # 测试用户信息访问
    endpoints_to_test = [
        ('userinfo', f"{LinkedInConfig.API_BASE}/userinfo"),
        ('people', f"{LinkedInConfig.API_BASE}/people/~"),
        ('me', f"{LinkedInConfig.API_BASE}/me"),
    ]
    
    for name, url in endpoints_to_test:
        try:
            response = requests.get(url, headers=headers)
            test_results[name] = {
                'status': response.status_code,
                'success': response.status_code == 200,
                'response': response.json() if response.status_code == 200 else response.text
            }
        except Exception as e:
            test_results[name] = {
                'status': 'ERROR',
                'success': False,
                'response': str(e)
            }
    
    return jsonify({
        'access_token_exists': bool(publisher.access_token),
        'person_urn': publisher.person_urn,
        'test_results': test_results
    })

@app.route('/debug')
def debug_info():
    """调试信息页面"""
    debug_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>调试信息</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 40px; }}
            .info {{ background: #f0f0f0; padding: 15px; margin: 10px 0; border-radius: 5px; }}
            .error {{ background: #ffebee; border-left: 4px solid #f44336; }}
            .success {{ background: #e8f5e9; border-left: 4px solid #4caf50; }}
            .warning {{ background: #fff3e0; border-left: 4px solid #ff9800; }}
        </style>
    </head>
    <body>
        <h1>LinkedIn认证调试信息</h1>
        
        <div class="info {'success' if publisher.access_token else 'error'}">
            <h3>访问令牌状态</h3>
            <p>是否存在: {'是' if publisher.access_token else '否'}</p>
            <p>令牌预览: {publisher.access_token[:20] + '...' if publisher.access_token else '无'}</p>
        </div>
        
        <div class="info {'success' if publisher.person_urn else 'error'}">
            <h3>用户信息状态</h3>
            <p>Person URN: {'存在' if publisher.person_urn else '不存在'}</p>
            <p>URN值: {publisher.person_urn or '无'}</p>
        </div>
        
        <div class="info">
            <h3>环境配置</h3>
            <p>Client ID: {LinkedInConfig.CLIENT_ID[:10] + '...' if LinkedInConfig.CLIENT_ID != 'your_client_id' else '未配置'}</p>
            <p>Redirect URI: {LinkedInConfig.REDIRECT_URI}</p>
            <p>权限范围: {LinkedInConfig.SCOPE}</p>
        </div>
        
        <div class="info warning">
            <h3>LinkedIn应用配置检查清单</h3>
            <ol>
                <li>确保在LinkedIn开发者平台添加了以下产品:
                    <ul>
                        <li>Sign In with LinkedIn using OpenID Connect</li>
                        <li>Share on LinkedIn</li>
                    </ul>
                </li>
                <li>在Auth设置中添加回调URL: {LinkedInConfig.REDIRECT_URI}</li>
                <li>确保应用状态为"Live"或"In development"</li>
                <li>检查是否有API访问限制</li>
            </ol>
        </div>
        
        <div class="info warning">
            <h3>解决步骤</h3>
            <ol>
                <li>确保已正确设置环境变量</li>
                <li>点击"LinkedIn授权登录"完成认证</li>
                <li>如果仍有问题，点击 <a href="/test_permissions">测试权限</a></li>
                <li>检查浏览器控制台的错误信息</li>
            </ol>
        </div>
        
        <p><a href="/">返回主页</a> | <a href="/api/status">查看API状态</a></p>
    </body>
    </html>
    """
    return debug_html

if __name__ == '__main__':
    # 验证环境变量
    required_vars = ['LINKEDIN_CLIENT_ID', 'LINKEDIN_CLIENT_SECRET']
    missing_vars = [var for var in required_vars if not os.getenv(var)]
    
    if missing_vars:
        print("❌ 缺少必要的环境变量:")
        for var in missing_vars:
            print(f"   - {var}")
        print("\n请检查 .env 文件或设置环境变量")
        exit(1)
    
    print("✅ 环境变量配置正确")
    print("LinkedIn自动发布服务启动中...")
    print("请确保已在LinkedIn开发者平台创建应用并配置:")
    print("- Client ID:", os.getenv('LINKEDIN_CLIENT_ID')[:10] + "...")
    print("- Redirect URI:", os.getenv('LINKEDIN_REDIRECT_URI'))
    print("\n访问 http://localhost:5000 开始使用")
    
    app.run(debug=True, host='0.0.0.0', port=int(os.getenv('PORT', 5000)))