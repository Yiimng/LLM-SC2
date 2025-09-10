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

        # 资源标签页
        self.resources_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.resources_frame, text="📊 资源状态")
        self.resources_text = scrolledtext.ScrolledText(
            self.resources_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.resources_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 建筑标签页
        self.buildings_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.buildings_frame, text="🏗️ 建筑状态")
        self.buildings_text = scrolledtext.ScrolledText(
            self.buildings_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.buildings_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 单位标签页
        self.units_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.units_frame, text="⚔️ 单位状态")
        self.units_text = scrolledtext.ScrolledText(
            self.units_frame,
            wrap=tk.WORD,
            font=("SimHei", 10),
            state=tk.DISABLED
        )
        self.units_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 配置按钮样式
        self.style.configure("Accent.TButton", foreground="#0066CC", font=("SimHei", 10, "bold"))

    def _toggle_text_state(self, text_widget, state):
        """同步切换文本框状态"""
        try:
            text_widget.config(state=state)
        except Exception as e:
            logging.error(f"切换文本框状态失败: {str(e)}")

    def _update_status_label(self, text):
        """安全更新状态标签"""
        try:
            self.root.after(0, lambda: self.status_label.config(text=text))
            logging.info(f"状态更新: {text}")
        except Exception as e:
            logging.error(f"更新状态标签失败: {str(e)}")

    def _update_progress_label(self, text):
        """更新进度提示标签"""
        try:
            self.root.after(0, lambda: self.progress_label.config(text=text))
        except Exception as e:
            logging.error(f"更新进度标签失败: {str(e)}")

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
            messagebox.showerror("日志错误", f"无法读取日志文件: {str(e)}")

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
                        sc2_env.Bot(sc2_env.Race.zerg, sc2_env.Difficulty.easy)
                    ],
                    agent_interface_format=features.AgentInterfaceFormat(
                        feature_dimensions=features.Dimensions(screen=84, minimap=64),
                        use_feature_units=True,
                        raw_resolution=64,
                        use_camera_position=True
                    ),
                    step_mul=16,
                    game_steps_per_episode=0,
                    visualize=True,
            ) as env:
                self.env_started = True
                self.game_running = True
                self._update_status_label(f"状态: 游戏环境加载成功 - 地图: {self.map_name}")
                logging.info("SC2环境加载成功，开始获取观测数据")

                while self.game_running:
                    # 获取最新观测数据
                    timesteps = env.step(actions=[actions.FUNCTIONS.no_op()])
                    with self.lock:
                        self.observation = timesteps[0]
                    time.sleep(0.1)  # 降低CPU占用

        except sc2_env.SC2EnvError as e:
            error_msg = f"SC2环境错误: {str(e)}\n"
            error_msg += "可能原因：\n1. 星际争霸2未正确安装\n"
            error_msg += f"2. 地图 {self.map_name} 不存在\n"
            error_msg += "3. SC2路径未正确配置（需用--sc2_path参数指定）"
            logging.error(error_msg)
            self._show_error_message("环境启动失败", error_msg)

        except Exception as e:
            error_msg = f"游戏环境异常: {str(e)}"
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
            self.resources_text.insert(tk.END, message + "\n")
            self._toggle_text_state(self.resources_text, tk.DISABLED)
        self.root.after(0, update_error_text)

    def update_status(self):
        """更新所有状态信息"""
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
                return

            self._update_progress_label("正在获取游戏数据...")
            with self.lock:
                obs = self.observation.observation

            # 检查必要属性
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

            self._update_status_label(f"状态: 最后刷新于 {time.strftime('%H:%M:%S')}")
            self._update_progress_label("刷新完成")
            logging.info("状态刷新成功")

        except Exception as e:
            error_msg = f"刷新时出错: {str(e)}"
            logging.error(error_msg, exc_info=True)
            self._show_error_message("刷新失败", error_msg)
            self._update_progress_label(f"刷新出错: {str(e)[:20]}...")

        finally:
            self.is_refreshing = False
            self.refresh_btn.config(state=tk.NORMAL)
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

            self.resources_text.insert(tk.END, "\n".join(resource_info + score_info) + "\n")
        except Exception as e:
            self.resources_text.insert(tk.END, f"获取资源信息出错: {str(e)}\n")

        self._toggle_text_state(self.resources_text, tk.DISABLED)

    def is_building(self, unit_type_id):
        """判断单位是否为建筑 - 修复了单位ID获取方式"""
        # 确保unit_type_id为Python整数
        if isinstance(unit_type_id, (np.ndarray, list)):
            unit_type_id = unit_type_id[0] if len(unit_type_id) > 0 else -1
        try:
            unit_type_id = int(unit_type_id)
        except:
            return False

        # 修复：正确获取建筑类型ID（通过调用方法获取实例）
        try:
            # 人族建筑
            terran_buildings = {
                units.Terran.CommandCenter().id,
                units.Terran.SupplyDepot().id,
                units.Terran.Barracks().id,
                units.Terran.Refinery().id,
                units.Terran.Factory().id,
                units.Terran.Starport().id,
                units.Terran.EngineeringBay().id,
                units.Terran.Armory().id,
                units.Terran.MissileTurret().id,
                units.Terran.Bunker().id
            }

            # 神族建筑
            protoss_buildings = {
                units.Protoss.Nexus().id,
                units.Protoss.Pylon().id,
                units.Protoss.Gateway().id,
                units.Protoss.Assimilator().id,
                units.Protoss.PhotonCannon().id
            }

            # 虫族建筑
            zerg_buildings = {
                units.Zerg.Hatchery().id,
                units.Zerg.Lair().id,
                units.Zerg.Hive().id,
                units.Zerg.SpawningPool().id,
                units.Zerg.Extractor().id,
                units.Zerg.Spire().id,
                units.Zerg.EvolutionChamber().id,
                units.Zerg.SporeCrawler().id,
                units.Zerg.SpineCrawler().id
            }

            all_buildings = terran_buildings | protoss_buildings | zerg_buildings
            return unit_type_id in all_buildings
        except Exception as e:
            logging.error(f"判断建筑类型时出错: {str(e)}")
            return False

    def get_unit_type_name(self, unit_type_id):
        """获取单位类型的可读名称 - 修复了单位ID获取方式"""
        # 确保unit_type_id为Python整数
        if isinstance(unit_type_id, (np.ndarray, list)):
            unit_type_id = unit_type_id[0] if len(unit_type_id) > 0 else -1
        try:
            unit_type_id = int(unit_type_id)
        except:
            return f"无效单位ID({unit_type_id})"

        # 查找单位类型名称
        try:
            # 人族单位
            for name in dir(units.Terran):
                if name.startswith('_'):
                    continue
                try:
                    unit = getattr(units.Terran, name)()
                    if unit.id == unit_type_id:
                        return f"Terran.{name}"
                except:
                    continue

            # 神族单位
            for name in dir(units.Protoss):
                if name.startswith('_'):
                    continue
                try:
                    unit = getattr(units.Protoss, name)()
                    if unit.id == unit_type_id:
                        return f"Protoss.{name}"
                except:
                    continue

            # 虫族单位
            for name in dir(units.Zerg):
                if name.startswith('_'):
                    continue
                try:
                    unit = getattr(units.Zerg, name)()
                    if unit.id == unit_type_id:
                        return f"Zerg.{name}"
                except:
                    continue

            return f"未知单位({unit_type_id})"
        except Exception as e:
            logging.error(f"获取单位名称时出错: {str(e)}")
            return f"未知单位({unit_type_id})"

    def get_unit_order_name(self, order_id):
        """获取单位当前指令的可读名称"""
        if isinstance(order_id, (np.ndarray, list)):
            order_id = order_id[0] if len(order_id) > 0 else -1
        try:
            order_id = int(order_id)
        except:
            return f"无效指令({order_id})"

        for name, func in actions.FUNCTIONS.__dict__.items():
            if hasattr(func, 'id') and int(func.id) == order_id:
                return name.replace("_quick", "").replace("_screen", "")
        return f"空闲/未知({order_id})"

    def calculate_max_health(self, current_health, health_ratio):
        """计算最大生命值"""
        if health_ratio == 0 or current_health == 0:
            return current_health
        return round((current_health * 255) / health_ratio)

    def update_buildings(self, obs):
        """更新建筑状态信息"""
        self._toggle_text_state(self.buildings_text, tk.NORMAL)
        self.buildings_text.delete(1.0, tk.END)

        try:
            # 获取友方建筑
            feature_units = obs.feature_units
            alliances = feature_units[:, FeatureUnit.alliance]
            friendly_mask = (alliances == PlayerRelative.SELF)
            friendly_units = feature_units[friendly_mask]

            # 筛选建筑
            friendly_buildings = []
            for unit in friendly_units:
                unit_type = unit[FeatureUnit.unit_type]
                if self.is_building(unit_type):
                    friendly_buildings.append(unit)

            if not friendly_buildings:
                self.buildings_text.insert(tk.END, "=== 建筑状态 ===\n\n未检测到友方建筑\n")
                self.buildings_text.insert(tk.END, "提示：建造建筑后刷新查看详情\n")
                self._toggle_text_state(self.buildings_text, tk.DISABLED)
                return

            # 建筑统计
            building_counts = {}
            for unit in friendly_buildings:
                unit_name = self.get_unit_type_name(unit[FeatureUnit.unit_type])
                building_counts[unit_name] = building_counts.get(unit_name, 0) + 1

            self.buildings_text.insert(tk.END, "=== 建筑状态 ===\n\n【建筑统计】\n")
            for name, count in sorted(building_counts.items()):
                self.buildings_text.insert(tk.END, f"• {name}: {count}个\n")

            # 建筑详情
            self.buildings_text.insert(tk.END, "\n【建筑详情】\n")
            for idx, unit in enumerate(friendly_buildings, 1):
                unit_type_id = unit[FeatureUnit.unit_type]
                current_health = unit[FeatureUnit.health]
                health_ratio = unit[FeatureUnit.health_ratio]
                max_health = self.calculate_max_health(current_health, health_ratio)
                build_progress = unit[FeatureUnit.build_progress] * 100  # 转换为百分比

                unit_name = self.get_unit_type_name(unit_type_id)
                progress_str = f"（建造中: {build_progress:.1f}%）" if 0 < build_progress < 100 else ""

                self.buildings_text.insert(
                    tk.END,
                    f"{idx}. {unit_name} | 生命值: {current_health}/{max_health} {progress_str}\n"
                )

        except Exception as e:
            self.buildings_text.insert(tk.END, f"获取建筑信息出错: {str(e)}\n")
            logging.error(f"获取建筑信息出错: {str(e)}", exc_info=True)

        self._toggle_text_state(self.buildings_text, tk.DISABLED)

    def update_units(self, obs):
        """更新单位状态信息"""
        self._toggle_text_state(self.units_text, tk.NORMAL)
        self.units_text.delete(1.0, tk.END)

        try:
            # 获取友方战斗单位
            feature_units = obs.feature_units
            alliances = feature_units[:, FeatureUnit.alliance]
            friendly_mask = (alliances == PlayerRelative.SELF)
            friendly_units = feature_units[friendly_mask]

            # 筛选非建筑单位
            friendly_military = []
            for unit in friendly_units:
                unit_type = unit[FeatureUnit.unit_type]
                if not self.is_building(unit_type):
                    friendly_military.append(unit)

            if not friendly_military:
                self.units_text.insert(tk.END, "=== 单位状态 ===\n\n未检测到友方单位\n")
                self.units_text.insert(tk.END, "提示：训练单位后刷新查看详情\n")
                self._toggle_text_state(self.units_text, tk.DISABLED)
                return

            # 单位统计
            unit_counts = {}
            for unit in friendly_military:
                unit_name = self.get_unit_type_name(unit[FeatureUnit.unit_type])
                unit_counts[unit_name] = unit_counts.get(unit_name, 0) + 1

            self.units_text.insert(tk.END, "=== 单位状态 ===\n\n【单位统计】\n")
            for name, count in sorted(unit_counts.items()):
                self.units_text.insert(tk.END, f"• {name}: {count}个\n")

            # 单位详情
            self.units_text.insert(tk.END, "\n【单位详情】\n")
            for idx, unit in enumerate(friendly_military, 1):
                unit_type_id = unit[FeatureUnit.unit_type]
                current_health = unit[FeatureUnit.health]
                health_ratio = unit[FeatureUnit.health_ratio]
                max_health = self.calculate_max_health(current_health, health_ratio)
                order_id = unit[FeatureUnit.order_id_0]
                is_selected = unit[FeatureUnit.is_selected]

                unit_name = self.get_unit_type_name(unit_type_id)
                order_name = self.get_unit_order_name(order_id)
                selected_str = "（已选中）" if is_selected else ""

                self.units_text.insert(
                    tk.END,
                    f"{idx}. {unit_name} | 生命值: {current_health}/{max_health} | 状态: {order_name} {selected_str}\n"
                )

        except Exception as e:
            self.units_text.insert(tk.END, f"获取单位信息出错: {str(e)}\n")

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
