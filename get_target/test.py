import os
os.environ["SC2PATH"] = r"D:\StarCraft II"

from pysc2.env import sc2_env
from pysc2.lib import actions, features
from absl import app
from pysc2.lib import actions
import time
from PIL import Image
from dashscope import Generation, MultiModalConversation
from get_target.utils.mss_tools import grab_sc2_frame, move_mouse_to
from get_target.utils.dynamic_screen import get_dynamic_screen



def get_pic(timestep, obs, use_mss=True):

    screen_path = "get_target/picture/screen_shot/"
    mini_path = "get_target/picture/mini_map/"
    if use_mss:
        save_path = [os.path.join(screen_path, f"screen_{timestep}.png"), os.path.join(mini_path, f"mini_{timestep}.png")]
        grab_sc2_frame(save_path)
    else:
        if "rgb_screen" in obs and obs["rgb_screen"].ndim == 3:
            rgb_screen = obs["rgb_screen"].astype("uint8")
            Image.fromarray(rgb_screen).save(os.path.join(screen_path, f"screen_{timestep}.png"))

        if "rgb_minimap" in obs and obs["rgb_minimap"].ndim == 3:
            rgb_minimap = obs["rgb_minimap"].astype("uint8")
            Image.fromarray(rgb_minimap).save(os.path.join(mini_path, f"mini_{timestep}.png"))


def qwen_respond(pic_path, messages):
    if messages is None:
        messages = [
            {
                "role": "system",
                "content": """
                背景信息：  
                    任务模式为 **“DefeatZerglingsAndBanelings”**：  
                    - **胜利条件**：消灭该范围内所有红色目标。  
                    - **失败条件**：己方所有士兵（Marine）阵亡。  
                    
                    敌我单位特性：  
                    - **Zerglings**：近战，速度快，威胁在于快速接近并包围。  
                    - **Banelings**：近战自爆，速度中等，自爆伤害极高，若接近Marine会造成毁灭性伤害，应考虑优先快速消灭。  
                    - **Marines（己方单位）**：远程攻击，速度中等，适合风筝与集火。  
                    
                    提示信息：  
                    你是一名职业的 **StarCraft II 玩家**，玩家会周期性提供几处 **游戏截图** 和 **小地图截图**。  
                    你需要：  
                    1. 分析当前的局势（敌军位置、数量、威胁等级，己方兵力分布与状态）。  
                    2. 给出 **总体目标**（战略层面）。  
                    3. 将总体目标拆解为 **分目标**（战术层面），分目标不需要非常细节，但要比总体目标更具体。  
                    4. 在分目标中必须体现 **战术要点**（例如风筝、拉扯、站位、集火优先级、兵力分配）。  
                    
                    回答格式（严格遵循）：
                        总体目标：XXXX。  
                        分目标：  
                            1. XXX  
                            2. XXX  
                            3. XXX  
                    
                    输出要求：  
                    - 总体目标要概括当前局面下的首要战略意图。  
                    - 分目标要有逻辑顺序，体现执行路径。  
                    - 战术决策必须结合单位特性（例如利用Marine射程与风筝优势应对Zerglings和Banelings）。  
                """,
            }
        ]
    content = [{"image": pic_path[0][i]} for i in range(len(pic_path[0]))]
    content = content + [{"image": pic_path[1]}, {"text": "give your advice following the system roles and images."}]
    temp_user_message = {
        "role": "user",
        "content": content
        #     [
        #     {"image": pic_path[0]},
        #     {"image": pic_path[1]},
        #     {"text": "give your advice following the system roles and images."}
        # ]
    }

    messages.append(temp_user_message)
    response = MultiModalConversation.call(
        # 若没有配置环境变量，请用阿里云百炼API Key将下行替换为：api_key="sk-xxx",
        api_key=os.getenv("DASHSCOPE_API_KEY"),
        # 模型列表：https://help.aliyun.com/zh/model-studio/getting-started/models
        model="qwen-vl-max",
        messages=messages,
    )
    messages.append(response['output']['choices'][0]['message'])
    return response['output']['choices'][0]['message']['content'][0]['text'], messages


def get_latest_images(screen_dir="get_target/picture/screen_shot/", mini_dir="get_target/picture/mini_map/"):
    """
    检索两个目录，返回最新的 screen 和 mini 图片路径。
    如果文件夹为空，返回 None。
    """
    latest_screen, latest_mini = None, None

    # 获取最新的 screen
    if os.path.exists(screen_dir) and os.listdir(screen_dir):
        files = [os.path.join(screen_dir, f) for f in os.listdir(screen_dir)]
        files = [f for f in files if os.path.isfile(f)]
        latest_screen = max(files, key=os.path.getmtime)

    # 获取最新的 mini
    if os.path.exists(mini_dir) and os.listdir(mini_dir):
        files = [os.path.join(mini_dir, f) for f in os.listdir(mini_dir)]
        files = [f for f in files if os.path.isfile(f)]
        latest_mini = max(files, key=os.path.getmtime)

    return latest_screen, latest_mini


def main(argv):
    # 创建环境


    # env = sc2_env.SC2Env(
    #     map_name="MoveToBeacon",
    #     players=[sc2_env.Agent(sc2_env.Race.terran)],
    #     agent_interface_format=features.AgentInterfaceFormat(
    #         feature_dimensions=features.Dimensions(screen=84, minimap=64),
    #         # rgb_dimensions=features.Dimensions(screen=(1920, 1080), minimap=(512, 512)),
    #         action_space=actions.ActionSpace.FEATURES
    #     ),
    #     step_mul=8,    # 每次 step 的游戏帧数
    #     game_steps_per_episode=20000,  # 不限制步数
    #     visualize=True
    # )
    # env = sc2_env.SC2Env(
    #     map_name="PortAleksander",
    #     players=[
    #         sc2_env.Agent(sc2_env.Race.terran),
    #         sc2_env.Bot(sc2_env.Race.zerg, sc2_env.Difficulty.very_easy)
    #     ],
    #     agent_interface_format=features.AgentInterfaceFormat(
    #         feature_dimensions=features.Dimensions(screen=84, minimap=64),
    #         # rgb_dimensions=features.Dimensions(screen=(1280, 720), minimap=(256, 256)),
    #         action_space=sc2_env.ActionSpace.FEATURES  # 👈 注意这里用 sc2_env.ActionSpace
    #     ),
    #     step_mul=8,
    #     realtime=True,
    #     visualize=True
    # )
    env = sc2_env.SC2Env(
        map_name="DefeatZerglingsAndBanelings",
        # map_name="Simple64",
        players=[
            sc2_env.Agent(sc2_env.Race.terran),
            sc2_env.Bot(sc2_env.Race.zerg, sc2_env.Difficulty.very_easy)
        ],
        agent_interface_format=features.AgentInterfaceFormat(
            feature_dimensions=features.Dimensions(screen=84, minimap=64),
            # rgb_dimensions=features.Dimensions(screen=(1280, 720), minimap=(256, 256)),
            action_space=sc2_env.ActionSpace.FEATURES  # 👈 注意这里用 sc2_env.ActionSpace
        ),
        step_mul=8,
        realtime=True,
        visualize=True
    )
    # 这里可以添加与环境交互的代码
    # 进入环境循环
    timestep = env.reset()
    messages = None
    for i in range(100000):  # 保存5帧作为示例
        obs = timestep[0].observation

        # 屏幕截图
        if i % 20 == 0:
            get_pic(i, obs)
            screen_path, mini_path = get_latest_images()
            # screen_path, mini_path = get_dynamic_screen(i)
            res, messages = qwen_respond([[screen_path], mini_path], messages)
            print(res)
            print("\n")

        # 随机执行一个 no_op 动作继续游戏
        action = actions.FUNCTIONS.no_op()
        timestep = env.step([action])
        time.sleep(0.01)



    # 选择全部单位
    select_all = actions.FUNCTIONS.select_army("select")
    # 移动到屏幕中央
    move = actions.FUNCTIONS.Move_screen("now", (40, 40))

    timestep = env.step([select_all])
    timestep = env.step([move])
    while True:
        # 随机动作（这里只是示例，实际应用可接入智能体）
        action = actions.FUNCTIONS.no_op()
        timestep = env.step([action])

        if timestep[0].last():  # 判断回合是否结束
            break
        else:
            time.sleep(0.25)
    env.close()

def get_target(obs, i):
    get_pic(i, obs)
    messages = None
    screen_path, mini_path = get_latest_images()
    res, messages = qwen_respond([[screen_path], mini_path], messages)

    return res, messages


if __name__ == "__main__":
    app.run(main)