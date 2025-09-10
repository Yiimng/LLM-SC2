import tkinter as tk
from tkinter import scrolledtext, ttk, messagebox
import threading
import time
import logging
from pysc2.env import sc2_env
from pysc2.lib import actions, features, units
import sys
import numpy as np
from absl import flags
import traceback
import pygetwindow as gw
from pysc2.lib import features
import Call_LLM  # 大模型调用模块

# 是否需要大模型决策
if_Call_LLM = True

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    filename='sc2_monitor.log'
)

# 解析pysc2的flags配置
FLAGS = flags.FLAGS
FLAGS(sys.argv)

# 从features模块导入关键枚举类
PlayerRelative = features.PlayerRelative
FeatureUnit = features.FeatureUnit
ScoreCumulative = features.ScoreCumulative
Player = features.Player


class SC2StatusMonitor:
    def __init__(self, root):
        self.root = root
        self.root.title("星际争霸2状态监控器 - Simple64地图")
        self.root.geometry("900x650")
        self.root.minsize(800, 600)

        # 配置中文字体
        self.style = ttk.Style()
        self.style.configure(".", font=("SimHei", 10))

        # 状态变量
        self.game_running = False
        self.observation = None
        self.lock = threading.Lock()
        self.map_name = "Simple64"
        self.env_started = False
        self.is_refreshing = False  # 标记是否正在刷新
        self.llm_decision = ""  # 存储大模型决策结果的变量
        self.llm_thread = None  # 大模型流式调用线程
        self.llm_decision_header = ""  # 决策头部信息（时间戳等）
        self.last_refresh_time = 0  # 最后刷新时间（用于限流）

        # 存储当前各标签页内容的变量（用于整合）
        self.current_resources = ""
        self.current_buildings = ""
        self.current_units = ""

        # 创建UI组件
        self.create_widgets()

        # 启动游戏环境线程
        self.start_game_thread()

    def create_widgets(self):
        """创建用户界面组件"""
        # 顶部控制区
        control_frame = ttk.Frame(self.root, padding=10)
        control_frame.pack(fill=tk.X, side=tk.TOP)

        # 刷新按钮
        self.refresh_btn = ttk.Button(
            control_frame,
            text="🔄 刷新状态",
            command=self.update_status,
            width=15,
            style="Accent.TButton"
        )
        self.refresh_btn.pack(side=tk.LEFT, padx=10)

        # 进度提示标签
        self.progress_label = ttk.Label(control_frame, text="", foreground="#666666")
        self.progress_label.pack(side=tk.LEFT, padx=10)

        # 状态标签
        self.status_label = ttk.Label(control_frame, text="状态: 初始化中...")
        self.status_label.pack(side=tk.LEFT, padx=20)

        # 日志按钮
        self.log_btn = ttk.Button(
            control_frame,
            text="📄 查看日志",
            command=self.show_log,
            width=10
        )
        self.log_btn.pack(side=tk.RIGHT, padx=10)

        # 退出按钮
        self.exit_btn = ttk.Button(
            control_frame,
            text="❌ 退出",
            command=self.on_exit,
            width=10
        )
        self.exit_btn.pack(side=tk.RIGHT, padx=10)

        # 标签页容器
        self.notebook = ttk.Notebook(self.root, padding=10)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # 1. 资源标签页
        self.resources_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.resources_frame, text="📊 资源状态")
        self.resources_text = scrolledtext.ScrolledText(
            self.resources_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.resources_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 2. 建筑标签页
        self.buildings_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.buildings_frame, text="🏗️ 建筑状态")
        self.buildings_text = scrolledtext.ScrolledText(
            self.buildings_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.buildings_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 3. 单位标签页
        self.units_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.units_frame, text="⚔️ 单位状态")
        self.units_text = scrolledtext.ScrolledText(
            self.units_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.units_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 4. 大模型决策标签页
        self.llm_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.llm_frame, text="🤖 大模型决策")
        self.llm_text = scrolledtext.ScrolledText(
            self.llm_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED,
            bg="#F8F9FA"  # 浅灰色背景，与其他标签页区分
        )
        self.llm_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 配置按钮样式
        self.style.configure("Accent.TButton", foreground="#0066CC", font=("SimHei", 10, "bold"))

    def _toggle_text_state(self, text_widget, state):
        """同步切换文本框状态（Tkinter UI操作必须主线程执行）"""
        try:
            text_widget.config(state=state)
        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"切换文本框状态失败: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)

    def _update_status_label(self, text):
        """安全更新状态标签"""
        try:
            self.root.after(0, lambda: self.status_label.config(text=text))
            logging.info(f"状态更新: {text}")
        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"更新状态标签失败: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)

    def _update_progress_label(self, text):
        """更新进度提示标签"""
        try:
            self.root.after(0, lambda: self.progress_label.config(text=text))
        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"更新进度标签失败: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)

    def _update_llm_decision_ui(self, decision_content):
        """线程安全地更新大模型决策标签页内容"""
        def update_ui():
            self._toggle_text_state(self.llm_text, tk.NORMAL)
            self.llm_text.delete(1.0, tk.END)
            self.llm_text.insert(tk.END, decision_content)
            self._toggle_text_state(self.llm_text, tk.DISABLED)
            logging.info("大模型决策UI初始化完成")
        self.root.after(0, update_ui)

    def _on_llm_chunk(self, chunk_text):
        """接收大模型流式分块的回调"""
        def update_ui():
            # 追加流式内容并自动滚动到底部
            self._toggle_text_state(self.llm_text, tk.NORMAL)
            self.llm_text.insert(tk.END, chunk_text)
            self.llm_text.see(tk.END)
            self._toggle_text_state(self.llm_text, tk.DISABLED)

            # 更新进度显示
            total_length = len(self.llm_text.get(1.0, tk.END).strip()) - len(self.llm_decision_header.strip())
            self._update_progress_label(f"生成中（已接收 {total_length} 字符）...")
        self.root.after(0, update_ui)

    def _on_llm_finish(self):
        """大模型流式生成完成后的回调"""
        def update_ui():
            # 添加完成标记
            self._toggle_text_state(self.llm_text, tk.NORMAL)
            self.llm_text.insert(tk.END, "\n\n" + "="*50 + "\n✅ 决策生成完毕，可按优先级执行")
            self.llm_text.see(tk.END)
            self._toggle_text_state(self.llm_text, tk.DISABLED)

            # 恢复UI状态
            self.is_refreshing = False
            self.refresh_btn.config(state=tk.NORMAL)
            self._update_progress_label("✅ 刷新完成（含流式决策）")
        self.root.after(0, update_ui)

    def _on_llm_error(self, error_msg):
        """大模型调用错误的回调"""
        def update_ui():
            # 显示错误信息
            self._toggle_text_state(self.llm_text, tk.NORMAL)
            self.llm_text.delete(1.0, tk.END)
            error_content = self.llm_decision_header + f"⚠️ 大模型调用失败：\n{error_msg[:500]}..."
            self.llm_text.insert(tk.END, error_content)
            self._toggle_text_state(self.llm_text, tk.DISABLED)

            # 恢复UI状态
            self.is_refreshing = False
            self.refresh_btn.config(state=tk.NORMAL)
            self._update_progress_label("❌ 决策生成失败")
            self._show_error_message("大模型错误", error_msg[:300] + "...")
        self.root.after(0, update_ui)

    def show_log(self):
        """显示日志文件内容"""
        try:
            with open('sc2_monitor.log', 'r', encoding='utf-8') as f:
                log_content = f.read()

            log_window = tk.Toplevel(self.root)
            log_window.title("调试日志")
            log_window.geometry("800x500")

            log_text = scrolledtext.ScrolledText(log_window, wrap=tk.WORD, font=("SimHei", 10))
            log_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
            log_text.insert(tk.END, log_content)
            log_text.config(state=tk.DISABLED)
        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"无法读取日志文件: {str(e)}\n完整追溯:\n{stack_info}"
            messagebox.showerror("日志错误", error_msg)
            logging.error(error_msg)

    def start_game_thread(self):
        """启动游戏环境线程"""
        self._update_status_label("状态: 启动游戏线程...")
        self.game_thread = threading.Thread(target=self.run_game_env, daemon=True)
        self.game_thread.start()
        self.root.after(1000, self.check_game_status)

    def check_game_status(self):
        """检查游戏状态并更新UI"""
        if not self.game_running:
            if not self.env_started:
                self._update_status_label("状态: 等待游戏环境启动...")
            else:
                self._update_status_label("状态: 游戏环境已关闭")
            self.root.after(1000, self.check_game_status)
        else:
            self._update_status_label(f"状态: 游戏运行中 - 地图: {self.map_name}")

    def run_game_env(self):
        """运行SC2游戏环境"""
        try:
            self._update_status_label("状态: 尝试加载SC2环境...")
            logging.info("开始加载SC2环境")

            with sc2_env.SC2Env(
                    map_name=self.map_name,
                    players=[
                        sc2_env.Agent(sc2_env.Race.terran),
                        sc2_env.Bot(sc2_env.Race.zerg, sc2_env.Difficulty.hard)
                    ],
                    agent_interface_format=features.AgentInterfaceFormat(
                        feature_dimensions=features.Dimensions(screen=84, minimap=64),
                        use_feature_units=True,
                        # use_raw_actions=True,
                        # use_raw_units=True,
                        raw_resolution=64,
                        use_camera_position=True
                    ),
                    realtime=True,
                    step_mul=16,
                    game_steps_per_episode=0,
                    visualize=False,
                    save_replay_episodes=False
            ) as env:
                self.env_started = True
                self.game_running = True
                self._update_status_label(f"状态: 游戏环境加载成功 - 地图: {self.map_name}")
                logging.info("SC2环境加载成功，开始获取观测数据")

                while self.game_running:
                    timesteps = env.step(actions=[actions.FUNCTIONS.no_op()])
                    with self.lock:
                        self.observation = timesteps[0]
                    time.sleep(0.1)  # 降低CPU占用

        except sc2_env.SC2EnvError as e:
            stack_info = traceback.format_exc()
            error_msg = f"SC2环境错误: {str(e)}\n"
            error_msg += "可能原因：\n1. 星际争霸2未正确安装\n"
            error_msg += f"2. 地图 {self.map_name} 不存在\n"
            error_msg += "3. SC2路径未正确配置（需用--sc2_path参数指定）\n"
            error_msg += f"完整追溯:\n{stack_info}"
            logging.error(error_msg)
            self._show_error_message("环境启动失败", error_msg)

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"游戏环境异常: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)
            self._show_error_message("程序错误", error_msg)

        finally:
            with self.lock:
                self.game_running = False
            self._update_status_label("状态: 游戏环境已关闭")
            logging.info("游戏环境线程结束")

    def _show_error_message(self, title, message):
        """在UI线程中显示错误消息"""
        self.root.after(0, lambda: messagebox.showerror(title, message))

        def update_error_text():
            self._toggle_text_state(self.resources_text, tk.NORMAL)
            self.resources_text.insert(tk.END, f"【错误报告】\n{message}\n\n")
            self._toggle_text_state(self.resources_text, tk.DISABLED)

        self.root.after(0, update_error_text)

    def integrate_and_print_all_content(self):
        """将资源、建筑、单位的所有内容整合为一个字符串"""
        # 构建整合头部（包含刷新时间）
        refresh_time = time.strftime('%Y-%m-%d %H:%M:%S')
        integration_header = f"=" * 80
        integration_header += f"\n📋 星际争霸2状态监控 - 完整数据快照（刷新时间：{refresh_time}）\n"
        integration_header += f"=" * 80 + "\n"

        # 整合各模块内容（带清晰分隔）
        integrated_content = integration_header
        integrated_content += f"\n【1. 资源状态】\n{self.current_resources}\n"
        integrated_content += f"-" * 80 + "\n"
        integrated_content += f"\n【2. 建筑状态】\n{self.current_buildings}\n"
        integrated_content += f"-" * 80 + "\n"
        integrated_content += f"\n【3. 单位状态（兵力）】\n{self.current_units}\n"
        integrated_content += f"=" * 80 + "\n\n"

        # 打印到控制台并记录日志
        print(integrated_content)
        logging.info("已生成完整状态快照并打印到控制台")
        return integrated_content

    def update_status(self):
        """更新所有状态信息（含流式大模型调用）"""
        # 限流保护（10秒内不能重复刷新）
        current_time = time.time()
        if current_time - self.last_refresh_time < 10:
            messagebox.showinfo("冷却中", "请10秒后再刷新（避免频繁调用大模型）")
            return
        self.last_refresh_time = current_time

        if self.is_refreshing:
            return

        self.is_refreshing = True
        self._update_progress_label("正在准备刷新...")
        self.refresh_btn.config(state=tk.DISABLED)

        try:
            with self.lock:
                is_valid = (self.game_running and
                            self.observation is not None and
                            hasattr(self.observation, 'observation'))

            if not is_valid:
                self._toggle_text_state(self.resources_text, tk.NORMAL)
                self.resources_text.delete(1.0, tk.END)

                if not self.game_running:
                    msg = "刷新失败：游戏环境未运行\n"
                    msg += "请检查：\n1. 星际争霸2窗口是否正常打开\n"
                    msg += f"2. {self.map_name}地图是否加载成功"
                elif self.observation is None:
                    msg = "刷新失败：未获取到游戏观测数据\n"
                    msg += "请等待1-2秒后重试（环境需时间初始化）"
                else:
                    msg = "刷新失败：观测数据格式异常\n"
                    msg += "可能原因：SC2环境版本不兼容"

                self.resources_text.insert(tk.END, msg + "\n")
                self._toggle_text_state(self.resources_text, tk.DISABLED)
                logging.warning("刷新失败：" + msg)
                self._update_progress_label("刷新失败")
                self._update_llm_decision_ui(f"⚠️ 无法获取决策：{msg}")
                return

            self._update_progress_label("正在获取游戏数据...")
            with self.lock:
                obs = self.observation.observation

            # 增强校验：确认obs包含关键属性
            required_attrs = ['player', 'score_cumulative', 'feature_units']
            if not all(hasattr(obs, attr) for attr in required_attrs):
                raise ValueError(f"观测数据缺失关键属性！需包含：{required_attrs}")

            self._update_progress_label("正在更新资源信息...")
            self.update_resources(obs)
            time.sleep(0.2)

            self._update_progress_label("正在更新建筑信息...")
            self.update_buildings(obs)
            time.sleep(0.2)

            self._update_progress_label("正在更新单位信息...")
            self.update_units(obs)
            time.sleep(0.2)

            # 整合数据并调用大模型
            self._update_status_label(f"状态: 最后刷新于 {time.strftime('%H:%M:%S')}")
            self._update_progress_label("正在整合数据...")

            # 1. 整合游戏数据（作为大模型输入）
            game_data = self.integrate_and_print_all_content()

            # 2. 处理大模型调用
            if if_Call_LLM:
                # 初始化决策UI
                self.llm_decision_header = (
                    f"📅 决策生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                    f"{'=' * 60}\n"
                    "🔄 正在生成决策...（实时流式输出，请勿重复刷新）\n\n"
                )
                self.root.after(0, lambda: self._update_llm_decision_ui(self.llm_decision_header))

                # 停止旧的大模型线程
                if self.llm_thread and self.llm_thread.is_alive():
                    self._update_progress_label("⚠️ 等待上一次决策完成...")
                    self.llm_thread.join(timeout=3)

                # 启动新的流式调用线程
                self.llm_thread = threading.Thread(
                    target=Call_LLM.get_llm_decision,
                    args=(game_data,),
                    kwargs={
                        "chunk_callback": self._on_llm_chunk,
                        "finish_callback": self._on_llm_finish,
                        "error_callback": self._on_llm_error
                    },
                    daemon=True
                )
                self.llm_thread.start()
                logging.info("大模型流式调用线程已启动")

            else:
                # 未启用大模型时的提示
                self.llm_decision = (
                    "ℹ️ 未启用大模型决策（if_Call_LLM=False）\n"
                    "如需获取决策，请修改主程序顶部的`if_Call_LLM = True`并重启"
                )
                self._update_llm_decision_ui(self.llm_decision)
                # 恢复UI状态
                self.is_refreshing = False
                self.refresh_btn.config(state=tk.NORMAL)
                self._update_progress_label("✅ 刷新完成（未启用大模型）")

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"刷新时出错: {str(e)}\n完整追溯:\n{stack_info}"
            logging.error(error_msg)
            self._show_error_message("刷新失败", error_msg)
            self._update_progress_label(f"刷新出错: {str(e)[:20]}...")
            self._update_llm_decision_ui(f"⚠️ 刷新异常：\n{str(e)}")
            # 恢复UI状态
            self.is_refreshing = False
            self.refresh_btn.config(state=tk.NORMAL)

        finally:
            # 仅在非大模型调用或调用失败时处理
            if not (if_Call_LLM and self.llm_thread and self.llm_thread.is_alive()):
                self.is_refreshing = False
                self.refresh_btn.config(state=tk.NORMAL)
            # 3秒后清空进度标签
            self.root.after(3000, lambda: self._update_progress_label(""))

    def update_resources(self, obs):
        """更新资源状态信息"""
        self._toggle_text_state(self.resources_text, tk.NORMAL)
        self.resources_text.delete(1.0, tk.END)

        try:
            # 基础资源信息
            player_data = obs.player
            resource_info = [
                "=== 资源状态 ===",
                f"晶体矿: {player_data[Player.minerals]}",
                f"瓦斯: {player_data[Player.vespene]}",
                f"人口: {player_data[Player.food_used]}/{player_data[Player.food_cap]}",
                f"军队数量: {player_data[Player.army_count]}",
                f"工人数量: {player_data[Player.food_workers]}",
                f"闲置工人: {player_data[Player.idle_worker_count]}"
            ]

            # 累计得分信息
            score_data = obs.score_cumulative
            score_info = [
                "\n=== 累计统计 ===",
                f"总得分: {score_data[ScoreCumulative.score]}",
                f"累计采集晶体矿: {score_data[ScoreCumulative.collected_minerals]}",
                f"累计采集瓦斯: {score_data[ScoreCumulative.collected_vespene]}",
                f"摧毁敌方单位价值: {score_data[ScoreCumulative.killed_value_units]}",
                f"摧毁敌方建筑价值: {score_data[ScoreCumulative.killed_value_structures]}"
            ]

            # 拼接资源内容并更新UI
            resource_content = "\n".join(resource_info + score_info)
            self.resources_text.insert(tk.END, resource_content + "\n")
            self.current_resources = resource_content

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"获取资源信息出错: {str(e)}\n完整追溯:\n{stack_info}"
            self.resources_text.insert(tk.END, error_msg + "\n")
            self.current_resources = f"获取资源信息出错: {str(e)}"
            logging.error(error_msg)

        self._toggle_text_state(self.resources_text, tk.DISABLED)

    def is_building(self, unit_type_id):
        """判断单位是否为建筑"""
        if isinstance(unit_type_id, (np.ndarray, list)):
            unit_type_id = unit_type_id[0] if len(unit_type_id) > 0 else -1
        unit_type_id = int(unit_type_id)

        # 人族建筑
        terran_buildings = {
            int(units.Terran.CommandCenter), int(units.Terran.SupplyDepot), int(units.Terran.Barracks),
            int(units.Terran.Refinery), int(units.Terran.Factory), int(units.Terran.Starport),
            int(units.Terran.EngineeringBay), int(units.Terran.Armory), int(units.Terran.MissileTurret),
            int(units.Terran.Bunker)
        }

        # 神族建筑
        protoss_buildings = {
            int(units.Protoss.Nexus), int(units.Protoss.Pylon), int(units.Protoss.Gateway),
            int(units.Protoss.Assimilator), int(units.Protoss.PhotonCannon)
        }

        # 虫族建筑
        zerg_buildings = {
            int(units.Zerg.Hatchery), int(units.Zerg.Lair), int(units.Zerg.Hive),
            int(units.Zerg.SpawningPool), int(units.Zerg.Extractor), int(units.Zerg.Spire),
            int(units.Zerg.EvolutionChamber), int(units.Zerg.SporeCrawler), int(units.Zerg.SpineCrawler)
        }

        all_buildings = terran_buildings | protoss_buildings | zerg_buildings
        return unit_type_id in all_buildings

    def get_unit_type_name(self, unit_type_id):
        """获取单位类型的可读名称"""
        if isinstance(unit_type_id, np.ndarray):
            unit_type_id = int(unit_type_id.item()) if unit_type_id.size > 0 else -1
        elif isinstance(unit_type_id, list):
            unit_type_id = int(unit_type_id[0]) if len(unit_type_id) > 0 else -1
        else:
            unit_type_id = int(unit_type_id)

        # 遍历所有种族
        for race in [units.Terran, units.Zerg, units.Protoss]:
            for name, member in race.__members__.items():
                race_id = member.value
                if isinstance(race_id, np.ndarray):
                    race_id = int(race_id.item()) if race_id.size > 0 else -1
                else:
                    race_id = int(race_id)

                if race_id == unit_type_id:
                    return f"{race.__name__}.{name}"

        return f"未知单位({unit_type_id})"

    def get_unit_order_name(self, order_id):
        """获取单位当前指令的可读名称"""
        if isinstance(order_id, (np.ndarray, list)):
            order_id = order_id[0] if len(order_id) > 0 else -1
        order_id = int(order_id)

        # 遍历实际指令列表，匹配ID并返回名称
        for name, func in actions.FUNCTIONS.__dict__.items():
            if hasattr(func, 'id') and int(func.id) == order_id:
                # 简化指令名称
                simplified_name = name.replace("_quick", "").replace("_unit", "").replace("_pt", "")
                # 进一步简化种族后缀
                for race_suffix in ["_SCV", "_Drone", "_Probe", "_Marine", "_Zergling", "_Stalker"]:
                    simplified_name = simplified_name.replace(race_suffix, "")
                return simplified_name
        return f"无指令({order_id})"

    def get_unit_status(self, order_id):
        """根据单位指令ID判断状态"""
        if isinstance(order_id, (np.ndarray, list)):
            order_id = order_id[0] if len(order_id) > 0 else -1
        order_id = int(order_id)

        # 空闲指令ID列表
        idle_order_ids = [
            -1,  # 无指令
            0,  # no_op (无操作)
            101,  # Stop_quick
            555,  # Stop_Battlecruiser_quick
            496  # Stop_Building_quick
        ]

        # 工作中指令ID列表
        working_order_ids = [
            # 移动相关
            13,  # Move_pt
            14,  # Move_unit
            545,  # Move_Battlecruiser_pt
            546,  # Move_Battlecruiser_unit
            10,  # Scan_Move_pt
            11,  # Scan_Move_unit
            15,  # Patrol_pt
            16,  # Patrol_unit

            # 攻击相关
            2,  # Attack_pt
            3,  # Attack_unit
            4,  # Attack_Attack_pt
            5,  # Attack_Attack_unit
            539,  # Attack_Battlecruiser_pt
            540,  # Attack_Battlecruiser_unit

            # 采集相关
            102,  # Harvest_Gather_unit
            356,  # Harvest_Gather_Drone_unit
            357,  # Harvest_Gather_Mule_unit
            358,  # Harvest_Gather_Probe_unit
            359,  # Harvest_Gather_SCV_unit
            103,  # Harvest_Return_quick
            360,  # Harvest_Return_Drone_quick
            361,  # Harvest_Return_Mule_quick
            154,  # Harvest_Return_Probe_quick
            362,  # Harvest_Return_SCV_quick

            # 建造相关
            183,  # Build_Armory_pt
            36,  # Build_Assimilator_unit
            185,  # Build_Barracks_pt
            187,  # Build_CommandCenter_pt
            194,  # Build_Factory_pt
            34,  # Build_Nexus_pt
            222,  # Build_SupplyDepot_pt

            # 技能相关
            341,  # Effect_Stim_quick
            111,  # Effect_Blink_pt
            65  # Effect_PsiStorm_pt
        ]

        # 判断状态并返回
        if order_id in idle_order_ids:
            return "🟡 空闲"
        elif order_id in working_order_ids:
            return "🟢 工作中"
        else:
            return "🟢 工作中（未知指令）"

    def calculate_max_health(self, current_health, health_ratio):
        """计算最大生命值（处理边界情况）"""
        if health_ratio == 0 or current_health == 0:
            return current_health  # 避免除以0
        return round((current_health * 255) / health_ratio)

    def get_building_state(self, current_health, max_health, build_progress):
        """判断建筑物状态"""
        # 判断是否在建造中
        if 0 < build_progress < 100:
            progress_pct = round(build_progress, 1)
            return ("🟡 建造中", f"建造进度: {progress_pct}%")

        # 已建造完成，判断生命值状态
        health_pct = (current_health / max_health) * 100 if max_health > 0 else 0
        if health_pct >= 100:
            return ("🟢 完好", "生命值: 满")
        elif 70 <= health_pct < 100:
            return ("🟠 轻度受伤", f"生命值: {round(health_pct, 1)}%")
        elif 30 <= health_pct < 70:
            return ("🟠 中度受伤", f"生命值: {round(health_pct, 1)}%")
        else:
            return ("🔴 重度受伤", f"生命值: {round(health_pct, 1)}%")

    def update_buildings(self, obs):
        """更新建筑状态信息"""
        self._toggle_text_state(self.buildings_text, tk.NORMAL)
        self.buildings_text.delete(1.0, tk.END)

        # 用于存储建筑内容的列表
        building_content = []

        try:
            feature_units = obs.feature_units
            alliances = feature_units[:, FeatureUnit.alliance]

            # 友方建筑处理
            friendly_mask = (alliances == PlayerRelative.SELF)
            friendly_units = feature_units[friendly_mask]
            friendly_buildings = [unit for unit in friendly_units if self.is_building(unit[FeatureUnit.unit_type])]

            building_content.append("=== 建筑状态 ===")
            building_content.append("📌 友方建筑（我方）")
            if not friendly_buildings:
                building_content.append("未检测到友方建筑")
                building_content.append("提示：建造建筑后刷新查看详情\n")
            else:
                building_counts = {}
                for unit in friendly_buildings:
                    unit_name = self.get_unit_type_name(unit[FeatureUnit.unit_type])
                    building_counts[unit_name] = building_counts.get(unit_name, 0) + 1

                building_content.append("【友方建筑统计】")
                for name, count in sorted(building_counts.items()):
                    building_content.append(f"• {name}: {count}个")

                building_content.append("\n【友方建筑详情（含状态）】")
                for idx, unit in enumerate(friendly_buildings, 1):
                    print(unit.tag)
                    unit_type_id = unit[FeatureUnit.unit_type]
                    current_health = unit[FeatureUnit.health]
                    health_ratio = unit[FeatureUnit.health_ratio]
                    build_progress = unit[FeatureUnit.build_progress]
                    is_selected = unit[FeatureUnit.is_selected]

                    max_health = self.calculate_max_health(current_health, health_ratio)
                    state_label, state_desc = self.get_building_state(current_health, max_health, build_progress)

                    unit_name = self.get_unit_type_name(unit_type_id)
                    selected_str = "（已选中）" if is_selected else ""
                    health_str = f"生命值: {current_health}/{max_health}"

                    building_content.append(
                        f"{idx}. {unit_name} | {health_str} | 状态: {state_label} | {state_desc} {selected_str}"
                    )
                building_content.append("")

            # 敌方建筑处理
            enemy_mask = (alliances == PlayerRelative.ENEMY)
            enemy_units = feature_units[enemy_mask]
            enemy_buildings = [unit for unit in enemy_units if self.is_building(unit[FeatureUnit.unit_type])]

            building_content.append("🔴 敌方建筑（对手）")
            if not enemy_buildings:
                building_content.append("未检测到敌方建筑")
                building_content.append("提示：敌方建造建筑后刷新查看详情")
            else:
                enemy_building_counts = {}
                for unit in enemy_buildings:
                    unit_name = self.get_unit_type_name(unit[FeatureUnit.unit_type])
                    enemy_building_counts[unit_name] = enemy_building_counts.get(unit_name, 0) + 1

                building_content.append("【敌方建筑统计】")
                for name, count in sorted(enemy_building_counts.items()):
                    building_content.append(f"• {name}: {count}个")

                building_content.append("\n【敌方建筑详情（含状态）】")
                for idx, unit in enumerate(enemy_buildings, 1):
                    unit_type_id = unit[FeatureUnit.unit_type]
                    current_health = unit[FeatureUnit.health]
                    health_ratio = unit[FeatureUnit.health_ratio]
                    build_progress = unit[FeatureUnit.build_progress]
                    is_selected = unit[FeatureUnit.is_selected]

                    max_health = self.calculate_max_health(current_health, health_ratio)
                    state_label, state_desc = self.get_building_state(current_health, max_health, build_progress)

                    unit_name = self.get_unit_type_name(unit_type_id)
                    selected_str = "（已选中）" if is_selected else ""
                    health_str = f"生命值: {current_health}/{max_health}"

                    building_content.append(
                        f"{idx}. {unit_name} | {health_str} | 状态: {state_label} | {state_desc} {selected_str}"
                    )

            # 拼接建筑内容并更新UI
            building_content_str = "\n".join(building_content)
            self.buildings_text.insert(tk.END, building_content_str + "\n")
            self.current_buildings = building_content_str

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"获取建筑信息出错: {str(e)}\n完整追溯:\n{stack_info}"
            self.buildings_text.insert(tk.END, error_msg + "\n")
            self.current_buildings = f"获取建筑信息出错: {str(e)}"
            logging.error(error_msg)

        self._toggle_text_state(self.buildings_text, tk.DISABLED)

    def update_units(self, obs):
        """更新单位状态信息"""
        self._toggle_text_state(self.units_text, tk.NORMAL)
        self.units_text.delete(1.0, tk.END)

        # 用于存储单位内容的列表
        unit_content = []

        try:
            feature_units = obs.feature_units
            alliances = feature_units[:, FeatureUnit.alliance]

            # 友方单位处理（我方兵力）
            friendly_mask = (alliances == PlayerRelative.SELF)
            friendly_units = feature_units[friendly_mask]
            friendly_military = [unit for unit in friendly_units if not self.is_building(unit[FeatureUnit.unit_type])]

            unit_content.append("=== 单位状态（兵力） ===")
            unit_content.append("📌 友方单位（我方兵力）")
            if not friendly_military:
                unit_content.append("未检测到友方兵力")
                unit_content.append("提示：训练单位（如陆战队员、SCV）后刷新查看详情\n")
            else:
                # 友方兵力统计
                unit_counts = {}
                for unit in friendly_military:
                    unit_name = self.get_unit_type_name(unit[FeatureUnit.unit_type])
                    unit_counts[unit_name] = unit_counts.get(unit_name, 0) + 1

                unit_content.append("【友方兵力统计】")
                for name, count in sorted(unit_counts.items()):
                    unit_content.append(f"• {name}: {count}个")

                # 友方兵力详情
                unit_content.append("\n【友方兵力详情（含状态）】")
                for idx, unit in enumerate(friendly_military, 1):
                    print(unit[FeatureUnit.tag])
                    unit_type_id = unit[FeatureUnit.unit_type]
                    current_health = unit[FeatureUnit.health]
                    health_ratio = unit[FeatureUnit.health_ratio]
                    max_health = self.calculate_max_health(current_health, health_ratio)
                    order_id = unit[FeatureUnit.order_id_0]
                    is_selected = unit[FeatureUnit.is_selected]

                    unit_name = self.get_unit_type_name(unit_type_id)
                    unit_order = self.get_unit_order_name(order_id)
                    unit_work_status = self.get_unit_status(order_id)

                    selected_str = "（已选中）" if is_selected else ""

                    unit_content.append(
                        f"{idx}. {unit_name} | 生命值: {current_health}/{max_health} | "
                        f"状态: {unit_work_status} | 执行指令: {unit_order} {selected_str}"
                    )
                unit_content.append("")

            # 敌方单位处理（敌方兵力）
            enemy_mask = (alliances == PlayerRelative.ENEMY)
            enemy_units = feature_units[enemy_mask]
            enemy_military = [unit for unit in enemy_units if not self.is_building(unit[FeatureUnit.unit_type])]

            unit_content.append("🔴 敌方单位（敌方兵力）")
            if not enemy_military:
                unit_content.append("未检测到敌方兵力")
                unit_content.append("提示：敌方训练单位后刷新查看详情")
            else:
                # 敌方兵力统计
                enemy_unit_counts = {}
                for unit in enemy_military:
                    unit_name = self.get_unit_type_name(unit[FeatureUnit.unit_type])
                    enemy_unit_counts[unit_name] = enemy_unit_counts.get(unit_name, 0) + 1

                unit_content.append("【敌方兵力统计】")
                for name, count in sorted(enemy_unit_counts.items()):
                    unit_content.append(f"• {name}: {count}个")

                # 敌方兵力详情
                unit_content.append("\n【敌方兵力详情（含状态）】")
                for idx, unit in enumerate(enemy_military, 1):
                    unit_type_id = unit[FeatureUnit.unit_type]
                    current_health = unit[FeatureUnit.health]
                    health_ratio = unit[FeatureUnit.health_ratio]
                    max_health = self.calculate_max_health(current_health, health_ratio)
                    order_id = unit[FeatureUnit.order_id_0]
                    is_selected = unit[FeatureUnit.is_selected]

                    unit_name = self.get_unit_type_name(unit_type_id)
                    unit_order = self.get_unit_order_name(order_id)
                    unit_work_status = self.get_unit_status(order_id)
                    selected_str = "（已选中）" if is_selected else ""

                    unit_content.append(
                        f"{idx}. {unit_name} | 生命值: {current_health}/{max_health} | "
                        f"状态: {unit_work_status} | 执行指令: {unit_order} {selected_str}"
                    )

            # 拼接单位内容并更新UI
            unit_content_str = "\n".join(unit_content)
            self.units_text.insert(tk.END, unit_content_str + "\n")
            self.current_units = unit_content_str

        except Exception as e:
            stack_info = traceback.format_exc()
            error_msg = f"获取单位信息出错: {str(e)}\n完整追溯:\n{stack_info}"
            self.units_text.insert(tk.END, error_msg + "\n")
            self.current_units = f"获取单位信息出错: {str(e)}"
            logging.error(error_msg)

        self._toggle_text_state(self.units_text, tk.DISABLED)

    def on_exit(self):
        """退出程序"""
        with self.lock:
            self.game_running = False
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = SC2StatusMonitor(root)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        app.on_exit()
    except Exception as e:
        stack_info = traceback.format_exc()
        error_msg = f"主线程异常: {str(e)}\n完整追溯:\n{stack_info}"
        logging.error(error_msg)
        messagebox.showerror("致命错误", error_msg)
