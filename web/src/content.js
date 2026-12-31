/** Public display copy: source-aware descriptions, not claims of measured accuracy. */
export const statusNames = {
  detailed: "已深化建筑模型",
  facade: "沿街立面研究",
  massing: "简化体量模型",
  provisional: "轮廓边界待校准",
  construction: "施工地块",
  unlocated: "独立轮廓待确认",
};

// These views belong to the campus. The host identifies the gallery that
// carries the original camera, not a building to isolate when a match opens.
export const campusLandmarks = [
  { image: "saw-globe", host: "SAW", name: "大地球", aliases: ["Globe", "The World Turned Upside Down", "世界颠倒", "颠倒的世界", "地球仪"] },
  { image: "saw-artwork-tablet", host: "SAW", name: "地球铭牌", aliases: ["Globe plaque", "大地球铭牌", "Mark Wallinger"] },
  { image: "LIF-park-public", host: "MAR", name: "Lincoln’s Inn Fields", aliases: ["林肯公园", "Lincoln Inn Fields", "LIF"] },
  { image: "lincoln-northwest-gate", host: "MAR", name: "林肯公园西北入口", aliases: ["林肯公园入口", "林肯公园西北门", "LIF Northwest Gate"] },
  { image: "lincoln-southwest-crossing", host: "MAR", name: "林肯公园西南门斑马线", aliases: ["林肯公园西南入口", "LIF Southwest Crossing"] },
  { image: "LIF-bandstand", host: "MAR", name: "林肯公园八角亭", aliases: ["Bandstand"] },
  { image: "LIF-courts", host: "MAR", name: "林肯公园球场", aliases: ["球场", "LIF Courts"] },
  { image: "LIF-court-entry", host: "MAR", name: "林肯公园球场入口", aliases: ["球场入口", "LIF Court Entrance"] },
  { image: "ckk-forecourt", host: "CKK", name: "CKK前庭", aliases: ["前庭", "CKK广场", "CKK forecourt", "Cheng Kin Ku forecourt", "Lincoln’s Inn Fields benches"] },
  { image: "old-clare-approach", host: "OLD", name: "Old Building立体校标", aliases: ["校标", "LSE校标", "立体校标", "LSE大字", "LSE letters", "LSE sign", "Clare Market sign", "Old Building sign"] },
  { image: "old-clare-ramp", host: "OLD", name: "Clare Market花池与坡道", aliases: ["花池", "坡道", "Clare Market ramp", "Student Services Centre ramp"] },
  { image: "houghton-aldwych-gateway", host: "COL", name: "Houghton Street", aliases: ["霍顿街", "豪顿街"] },
  { image: "portsmouth-street", host: "MAR", name: "Portsmouth Street", aliases: ["朴茨茅斯街", "朴次茅斯街"] },
  { image: "portugal-serle-roadway", host: "CLM", name: "Portugal Street与Serle Street街角", aliases: ["葡萄牙街", "Portugal Street", "Serle Street"] },
  { image: "white-horse", host: "SHF", name: "Ye Old White Horse", aliases: ["白马酒吧", "白马酒馆", "White Horse", "Ye Olde White Horse", "2 St Clement’s Lane"] },
  { image: "clements-lane", host: "PAR", name: "St Clement’s Lane", aliases: ["克莱门特巷", "圣克莱门特巷", "Clements Lane"] },
  { image: "sheffield-street", host: "SAW", name: "Sheffield Street", aliases: ["谢菲尔德街"] },
  { image: "pea-sheffield-plate", host: "PEA", name: "谢菲尔德街路牌", aliases: ["Sheffield Street sign", "谢菲尔德街街牌"] },
  { image: "carey-telephone-kiosks", host: "LRB", name: "Carey Street红色电话亭", aliases: ["Carey Street", "红色电话亭"] },
  { image: "clements-inn-gateway", host: "PEL", name: "Clement’s Inn南口", aliases: ["Clement’s Inn", "克莱门特巷南口"] },
  { image: "lrb-watkins-front", host: "LRB", name: "图书馆正门", aliases: ["Library entrance", "LRB正门", "图书馆入口", "图书馆大门"] },
  { image: "lrb-gallery-window", host: "LRB", name: "图书馆展厅橱窗", aliases: ["Library Gallery", "图书馆展厅", "展厅橱窗"] },
  { image: "watkins-plaza", host: "LRB", name: "John Watkins Plaza", aliases: ["沃特金斯广场", "图书馆广场", "John Watkins广场"] },
  { image: "lse-square-paving", host: "CBG", name: "LSE Square", aliases: ["LSE广场", "校园广场"] },
];

export const buildingAliases = {
  CBG: ["中心楼", "中心大楼"],
  GIV: ["乔治四世", "乔治四世酒吧"],
  LCH: ["志愿者中心", "LSE Shop"],
  LRB: ["图书馆"],
  MAR: ["马歇尔楼", "马歇尔大楼"],
  OCS: ["老古玩店"],
  OLD: ["老楼", "老教学楼"],
  SAW: ["学生中心"],
  PEA: ["孔雀剧院"],
};

// Room numbers occur with dots, spaces and hyphens. Compare names without
// accents as well so a plain keyboard can find Plaza Café.
const roomKey = value => value.normalize("NFKD").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
const roomAliases = {
  "old-ssc": ["学生服务中心"],
  "old-foyer": ["Old Building foyer", "老楼门厅"],
  "saw-denning": ["Denning Learning Space", "Denning Learning Café", "Denning学习空间", "原咖啡厅"],
  "con-methodology": ["CON一层学习区"],
  "con-tea-point": ["CON一层茶水间"],
  "saw-three-tuns": ["Three Tuns Bar", "酒吧"],
};

export function roomSearch(buildings) {
  const rooms = [];
  for (const {code, bounds, interior, interiorSpaces} of buildings) {
    if (!bounds || !interior) continue;
    for (const {id, label} of interiorSpaces ?? []) {
      const keys = [id, label, ...(roomAliases[id] ?? [])].map(roomKey);
      rooms.push({code, id, label, keys});
    }
  }
  return query => {
    // Opening the room directory does not require a search term.
    if (query === undefined) return rooms;
    const term = roomKey(query);
    return term.length < 2 ? [] : rooms.filter(room => room.keys.some(key => key.includes(term)));
  };
}

export const buildingDetails = {
  "35L": {
    description: "Firoz Lalji Global Hub仍在施工。保留砖石立面内可见胶合木梁柱、东侧露台的施工板面和临时护边。",
    note: "施工状态参考2026年10月封顶现场和11月现场参观照片。局部尺度和临时设施按图照估算。",
    images: [["35l-east-worksite", "35号东侧露台与施工木构"], ["35l-timber-frame", "35号施工木结构与中庭"], ["35l-retained-exterior", "Lincoln’s Inn Fields一侧保留立面"]],
  },
  "49L": {
    entranceImage: "49l-corner-entrance",
    description: "Coopers的蓝灰色墙裙沿街角转折。四盏灯嵌在黑色拱篷上，楼上的提拉窗两侧装有深色百叶，顶层靠转角处留出双扇窗。",
    note: "窗格和雨篷参考校方照片，门洞进深与墙面弧度为估算。",
    images: [
      ["49l-exterior", "Coopers转角与街道"], ["49l-corner-entrance", "黑色拱篷与转角入口"],
      ["49l-corner-crown", "Coopers北立面的百叶窗与石雕卷饰"], ["49l-portsmouth-seam", "Coopers百叶窗与50号砖墙交界"],
      ["coopers-2026-dining-interior", "橄榄绿护墙与首层用餐席"], ["coopers-2026-panelling-interior", "暖光壁灯、皮椅与石面餐桌"]],
  },
  "61A": {
    description: "Kingsway一侧有三组橱窗和两道窄门。转角入口嵌在层层内收的石门套里，铜色窗框后是木饰面等候区和浅色接待台。",
    note: "门窗分格参考2025年现况图，接待区按2021年照片示意。",
    images: [
      ["61a-kingsway-shopfronts", "Kingsway三组橱窗与石门廊"], ["61a-kingsway-shopfront-detail", "青铜窗框与内收玻璃"],
      ["61a-kingsway-footway", "Kingsway石板步道与悬铃木"],
      ["61a-strand-underpass", "Strand Underpass出地坡道"],
      ["61a-kingsway-crown-house", "1 Kingsway转角"],
      ["61a-west-kingsway-frontages", "Kingsway西侧立面"],
      ["61a-interior", "四、六层楼板与双中庭"], ["61a-floor4-interior", "4层双中庭与柱网"],
      ["61a-floor6-interior", "6层双中庭与柱网"], ["61a-lobby4-interior", "4层电梯厅与木条吊顶"],
      ["61a-lobby6-interior", "6层电梯厅与中庭玻璃"], ["61a-portal", "街角三层石柱门户"],
      ["61a-belts", "三层连续石柱与金属窗间板"], ["61a-pavilion", "Kingsway天窗与坡屋面"],
      ["61a-exterior", "61 Aldwych转角入口与石材立面"],
    ],
  },
  "5LF": {
    description: "Lincoln’s Inn Fields北侧的四层排屋，以黄褐色砖墙、三列白色推拉窗和浅色底层构成立面。黑铁门后是五级台阶，两排窗下共有五只花箱。",
    note: "花木参考校方照片。屋顶、楼高与背面按现有资料估算。",
    images: [["5lf-exterior", "5 Lincoln’s Inn Fields砖立面与入口"], ["5lf-entrance", "黑铁门与窗下花箱"]],
  },
  "COW": {
    description: "Cowdray House的街角木门前有三级石阶，门顶是扇形气窗。沿Portugal Street转过红砖拱窗，可以看到奶油色木框的弧形凸窗。",
    note: "外门单扇净宽约73厘米。内门距离、窗后工位和路缘位置按照片估计。",
    images: [
      ["cow-exterior", "Cowdray House屋顶窗与砖石转角"],
      ["cow-entrance", "Cowdray House门廊与石阶"],
      ["cow-entrance-fanlight", "门楣与扇形气窗"],
      ["cow-portugal-arch", "红砖拱窗与石窗台"],
      ["cow-lane-paving", "St Clement’s Lane转角铺装"],
      ["cow-short-street", "Portugal Street砖石转角"],
      ["cow-portugal-bowed-window", "弧形木窗与竖帘"],
      ["cow-portugal-shopfront", "沿街办公室和临街车架"],
    ],
  },
  GIV: {
    description: "George IV坐落在Portugal Street和Portsmouth Street交会处。透过街角拱窗，可以看到芥末黄卡座、吊灯和木桶桌。沿街两面挂招牌上方是成对的砖石窗。",
    note: "首层陈设参考翻修后的校方照片。招牌图案、灯光和路桩位置按街景估计。",
    images: [
      ["giv-exterior", "George IV街角与屋顶"],
      ["giv-entrance", "街角拱窗与两面挂招牌"],
      ["giv-corner-bar", "从拱窗看卡座与吧台"],
      ["giv-portugal-kerb", "Portugal Street路缘与入口"],
      ["giv-portsmouth-arches", "Portsmouth Street拱窗与吊灯"],
    ],
  },
  "KGS": {
    description: "King’s Chambers的两组石材凸窗向街道展开，绿色陶瓷顶层与铅色弧顶构成屋顶轮廓。入口内凹的绿色半穹顶上有金色题字和日芒纹。弧形玻璃从双扇木门两侧向街面展开。",
    note: "入口按校方照片和建筑档案复原，进深与尺寸为估算值。",
    images: [["kgs-exterior", "King’s Chambers顶部凸窗与绿色陶砖"], ["kgs-portugal-portal", "King’s Chambers弧形侧窗与花岗岩台阶"], ["kgs-entrance", "King’s Chambers绿色半穹顶与镀金题字"], ["kgs-cupola", "King’s Chambers穹顶与铅皮拼缝"],
      ["kgs-rag-shop-window-interior", "RAG慈善店陈列与街面"]
    ],
  },
  LAK: {
    entranceImage: "lakatos-portugal-office-front",
    description: "Lakatos Building的两组白色木门分列凸窗两侧，右侧石柱上有楼名牌和读卡器。转到John Watkins Plaza一侧，石山花中央可以看到盾徽。",
    note: "首层参考校方2026年物业手册，广场侧参考2022年街景。窗帘、室内陈设和雕饰按照片估计。",
    images: [
      ["lak-exterior", "Lakatos转角砖石立面与坡顶"],
      ["lakatos-portugal-office-front", "Lakatos临街木门与弧形凸窗"],
      ["lak-west-door", "木门、门牌和内门厅"],
      ["lak-cycle-stands", "自行车架与临街窗台"],
      ["lakatos-plaza-gable", "John Watkins Plaza侧山花与盾徽"],
      ["lak-windows", "广场侧拱窗与窗楣"],
    ],
  },
  LCH: {
    description: "Lincoln Chambers的棋盘格门廊通向三处空间。左边是志愿者中心，中央木门通往主楼梯，右边是LSE Shop。",
    note: "中央门净宽约99厘米。窗后陈设依据实拍估计，商品会随季节更换。",
    images: [
      ["lch-exterior", "Lincoln Chambers沿街立面"],
      ["lch-entrance", "三面门廊与棋盘格地面"],
      ["lch-foyer", "木门与主楼梯"],
      ["lch-volunteer-windows", "志愿者中心临街座位"],
      ["lch-shop-windows", "LSE Shop橱窗"],
      ["lch-volunteer-reception-interior", "志愿服务台与沿街座位"],
      ["lch-volunteer-lounge-interior", "内院高窗与活动桌"],
    ],
  },
  "50L": {
    "description": "Portsmouth Street的50/50A连续门面以红砖、浅色窗框和石材拱形入口展开。50号双扇木门有六块凹入木板，深色木槛下接两级石阶，三联窗两侧有落水管。",
    "note": "楼体位置依据2022年规划总图，外壳覆盖50/50A。木门及入口饰面参考2026年LSE物业手册，其他临街细节参考同址实拍。构件尺度按照片估算。",
    "images": [
        ["portsmouth-flush-crossing", "Portsmouth Street无标线路缘接驳"],
        ["portsmouth-lincoln-connection", "Lincoln’s Inn Fields至Portsmouth Street步道"],
        [
            "50l-exterior",
            "50 Lincoln’s Inn Fields沿街立面"
        ],
        ["50l-threshold", "50号木槛与石阶"],
        ["50l-frontage", "50号三联窗与两侧落水管"]
    ]
},
  "51L": {
    "description": "51 Lincoln’s Inn Fields的两道浅石檐带绕过红砖转角。沿Sardinia Street可见白色提拉窗、红砖平拱和浅色石楔。",
    "note": "2026年LSE物业手册和校方实拍为参照，玻璃后的窗洞进深按照片估算。",
    "images": [
        [
            "51l-exterior",
            "51 Lincoln’s Inn Fields街角"
        ],
        ["51l-sardinia-sashes", "Sardinia Street砖拱与提拉窗"],
        ["51l-corner-pediment", "街角叠层石门头与深色基脚"],
        ["51l-curved-stone-belts", "转角两道石檐带"],
        ["51l-lincoln-fanlights", "51号临公园立面拱窗"],
        ["51l-arched-reveal", "51号拱窗玻璃与窗洞进深"]
    ]
},
  "PAR": {
    description: "尖拱砖券与石质题字横梁下，左侧是深绿木门，右侧单扇玻璃门内可见地垫与台阶。红瓦坡屋顶上排列四座带扇形斜撑的屋顶窗和两个通风帽。",
    note: "入口参照公开踏勘记录，玻璃门净宽0.76米。地下层PAR.LG.03按同室照片及校方布局资料重建十组案例桌，家具尺寸为估算。",
    images: [["par-exterior", "Parish Hall低门厅与红瓦坡屋顶"], ["par-entrance", "Parish Hall玻璃入口与深绿木门"], ["par-roof", "红瓦屋顶窗与扇形斜撑"], ["clements-lane", "St Clement’s Lane"], ["par-203-dual-screens-interior", "PAR.2.03双投影、讲台与原有窗洞"], ["par-lg03-teaching-wall-interior", "PAR.LG.03双投影、木门与原窗"]],
  },
  "PEA": {
    "description": "Peacock Theatre入口以三组双扇玻璃门、14枚铜色星芒、立体剧院名和悬挑双面招牌展开。上部浅色三列窗与临街浅挑格架相接，右侧低翼保留屋顶百叶，侧面为深色砖墙。",
    "note": "观众厅依据2022年图纸和2023年技术规格建模。池座入口局部依据2026年场馆导览和踏勘照片，未实测的楼梯标高和家具尺寸为估算。",
    "images": [["pea-exterior", "Peacock Theatre外观"], ["pea-paired-entrance", "Peacock三组双扇入口"], ["pea-frontage", "剧院入口、路桩与双黄线"], ["pea-side", "砖墙侧面与低位百叶"], ["pea-sheffield-plate", "谢菲尔德街路牌"], ["pea-interior", "Peacock观众厅与舞台"], ["pea-stalls-interior", "Peacock Stalls与舞台口"], ["pea-circle-interior", "Peacock楼座与池座"], ["pea-ticket-foyer-interior", "售票门厅与圆形吊顶"], ["pea-ticket-stair-interior", "红地毯楼梯与候场座席"], ["pea-stalls-bar-threshold", "池座酒吧、升降台与门槛"]]
},
  "PEL": {
    "description": "Pethick-Lawrence House银色门楣下，左边是旋转玻璃门，右边的单门通往接待台和客梯。",
    "note": "门前坡度与路桩位置依据照片估算。",
    "images": [["pel-exterior", "Pethick-Lawrence House塔楼"], ["pel-entrance", "银色门楣与旋转玻璃门"], ["pel-entry-photographed-approach", "入口黄框与红色立牌"], ["pel-entrance-reception", "首层接待与通道"], ["pel-reception-lift", "客梯入口"], ["clements-inn-gateway", "Clement’s Inn南口与步行门"]]
},
  POR: {
    description: "The Gilded Acorn书店开在Portsmouth Street与Sheffield Street的转角。沿着书车和橱窗绕到侧街，可以看到通往楼上的校门。",
    note: "书架和窗边陈列参考店内外照片，书车位置随营业情况变化。",
    images: [
      ["por-exterior", "1 Portsmouth Street转角与店面"],
      ["por-entrance", "转角入口与铅条橱窗"],
      ["por-bookstall", "橱窗与书车"],
      ["por-shop-threshold", "从转角望向书架"],
      ["por-sheffield-access-entrance", "Sheffield Street侧门"],
      ["por-entrance-stone-step", "校门踏步与铺地"],
      ["por-sheffield-stair-interior", "蓝色楼梯与木扶手"],
      ["por-stair-landing-interior", "转角与上平台"],
      ["por-roof", "红砖、烟囱与屋顶栏杆"],
    ],
  },
  "SAR": {
    description: "五组白色提拉窗下，浅色石檐横贯红砖墙面。黑色挂招牌标出木框双门，门前短坡嵌有18块采光玻璃。",
    note: "窗后陈设和车架位置按照片估计。茶水间展示2015年改造方案。",
    images: [
      ["sar-exterior", "Sardinia House红砖立面"],
      ["sar-windows", "木框玻璃门与挂招牌"],
      ["sar-approach", "入口短坡与方形采光块"],
      ["sar-lettering", "石檐校名与校徽"],
      ["sar-sashes", "三角窗楣与白色提拉窗"],
      ["sar-arched-window", "拱窗、玻璃和铁栏"],
      ["sar-street", "Sardinia Street行道树和车架"],
      ["sar-entrance-lifts", "五级石阶与平台升降机"],
      ["sar-platform-landing", "平台升降机与入口门"],
      ["sar-ground-floor-lift", "首层通道与红色客梯轿厢"],
    ],
  },
  "SHF": {
    entranceImage: "shf-street-entrance",
    primaryInteriorImage: "shf-portsmouth-link-interior",
    "description": "Sheffield Street的奶白门框分隔两扇深色格窗木门，入口旁设室外饮水器，浅石门槛接到红砖铺地。",
    "note": "入口参考LSE物业手册及2026年6月踏勘照片。三楼连通坡道按AccessAble实勘照片重建。",
    "images": [
      ["shf-portsmouth-link-interior", "三楼蓝门与连通坡道"],
      ["shf-portsmouth-landing-interior", "坡道至三楼转角"],
      ["shf-street-entrance", "Sheffield Street木门、上亮窗及室外饮水器"],
      ["shf-entry-and-clay-setts", "入口石门槛与红砖铺地"],
      ["white-horse", "Ye Old White Horse"],
        [
            "shf-exterior",
            "Sheffield Street四开间立面"
        ],
        ["shf-roof", "四个屋顶窗与棕砖窗列"],
        ["shf-blind-wall", "入口盲墙与门洞"],
        ["shf-street-glazing", "Sheffield Street沿街窗与窗洞深度"]
    ]
},
  STC: {
    description: "St Clement’s Lane主入口的红色门侧旁设有花槽，右侧短坡通向玻璃门。沿街保留了石板步道与地下窗护栏。",
    note: "门厅深度和路面高程依据照片估算。",
    images: [
      ["stc-lane-piers-and-footway", "St Clement’s Lane窗列、石路缘与地下窗护栏"],
      ["stc-genden-window-bays-interior", "GenDen落地窗、木椅与沿窗绿植"],
      ["stc-exterior", "St Clement’s窗列与转角平台"],
      ["stc-entrance", "St Clement’s Lane主入口与红色门侧"],
      ["stc-artwork", "Thames与银色艺术轮廓"],
      ["stc-attic-corner", "Thames艺术板与退台单窗"],
      ["stc-s08-teaching-wall-interior", "STC.S08教室的教学端与六组桌岛"],
    ],
  },
  COL: {
    description:
      "Columbia House的浅色石墙从Aldwych转入Houghton Street。Garrick街角入口用深色门框，透过玻璃可见吊灯和木桌椅。沿Houghton Street还有一组银框双门。",
    note: "首层座位按校方照片示意。地下层SKVP另有点餐区和用餐区视图。",
    images: [
      ["col-exterior", "Columbia House光整石柱与街角块石"],
      ["col-houghton", "Houghton街立面与屋顶窗"],
      ["col-garrick-entrance", "Garrick街角入口"],
      ["col-garrick-houghton", "Houghton Street的Garrick玻璃门"],
      ["houghton-aldwych-gateway", "Houghton Street南口通往Aldwych"],
      ["houghton-cycle-station", "Houghton Street自行车站"],
      ["col-entrance", "木门、铭牌与石门廊"],
      ["col-skvp-cart-interior", "带轮木货架与冷饮柜"],
    ],
  },
  CON: {
    description:
      "Connaught House的Houghton立面以连续石材框带、凹入窗列和分层檐口展开，Aldwych入口保留灰色花岗岩、浅色石材与后退玻璃门。",
    note: "Houghton窗列依据2020现状立面图，宽度按现有地图轮廓拟合；侧门下缘适配保留道路，屋顶进深和背面为估计。入口及CON.7.04会议室依据历史资料，不代表2026实测完整建筑。",
    images: [
      ["con-entrance", "Connaught House凹入门廊"],
      ["con-exterior", "Houghton窗列与Aldwych入口"],
      ["con-houghton", "Houghton连续石材框带与凹窗"],
      ["con-interior", "CON.7.04会议室，八席长桌与木饰面"],
      ["con-704-panels-interior", "CON.7.04木饰面与8席会议桌"]
    ],
  },
  MAR: {
    streetView: {name: "mar-lse-sign", label: "LSE校标"},
    primaryInteriorImage: "mar-hall",
    description: "Marshall Building面向林肯公园，浅色混凝土竖肋落在波特兰石裙楼上。北入口的LSE石刻位于斜顶玻璃上方。沿Portsmouth Street走到另一侧，红白立体校标紧邻窗下坐台，透过玻璃可见Great Hall楼梯。",
    note: "内部涵盖公共大厅、局部楼层、教室及B2体育馆。体育馆采用校方公布的净尺寸，观景廊和球场线位置按图照估算。",
    images: [
      ["mar-exterior", "Marshall Building北立面"],
      ["mar-lse-sign", "Portsmouth Street立体校标与窗下坐台"],
      ["mar-portsmouth-glass", "Portsmouth Street百叶窗与大厅楼梯"],
      ["mar-roof-garden", "八楼露台花槽与座椅"], ["mar-first-transfer-interior", "一层至二层结构支承"], ["mar-second-void-interior", "二层菱形挑空"], ["mar-second-lift-openings-interior", "二层电梯井开口"], ["mar-third-lift-openings-interior", "三层井口与混凝土核心"],
      ["mar-rear-wall", "西侧石墙、板缝与相邻窗列"],
      ["mar-lincolns-inn-loggias", "广场侧折角窗"],
      ["mar-lincolns-inn-returns", "内退玻璃与栏杆"],
      ["mar-academic-wings", "办公翼窗格"],
      ["mar-entrance", "Lincoln’s Inn Fields斜窗顶与两种入口门"],
      ["mar-entry-limestone", "北入口石刻与斜顶玻璃"],
      ["mar-podium-windows", "底座高窗"],
      ["mar-hall", "Great Hall公共大厅"],
      ["mar-stair", "弧形楼梯与平台连接"],
      ["mar-sports-hall-gallery-interior", "体育馆B1玻璃观景廊"],
      ["portsmouth-street", "Portsmouth Street铺装"],
      ["portsmouth-tree-pools", "Portsmouth Street树池与步行街"],
      ["portsmouth-bench", "街道长椅与铺装"],
      ["portsmouth-drainage", "石材接缝与排水篦子"],
      ["campus-rcs-streetfront", "RCS浅色石材立面"],
      ["campus-rcs-portico", "RCS入口柱廊"],
      ["mar-108-front-interior", "MAR.1.08完整阶梯座席与木条天花"],
      ["mar-204-teaching-interior", "MAR.2.04教学端与声学天花"],
      ["LIF-tree-contour", "Lincoln’s Inn Fields树冠"],
      ["LIF-park-public", "Lincoln’s Inn Fields公共建筑"],
      ["lincoln-western-hedge", "林肯公园西侧园路与绿篱"],
      ["lincoln-northwest-gate", "林肯公园西北入口"],
      ["lincoln-webster-frontage", "The Webster临林肯公园立面"],
      ["lincoln-southwest-crossing", "Lincoln’s Inn Fields西南门斑马线"],
      ["LIF-bandstand", "公园八角亭"],
      ["LIF-courts", "公园球场与透空围网"],
      ["LIF-court-entry", "球场开放入口"]
    ],
  },
  SAW: {
    primaryInteriorImage: "saw-public-interior",
    entranceImage: "saw-sheffield-entrance",
    description:
      "Sheffield Street转角的红砖屏风顺着街道折转。入口处，两组红色钢撑托起雨篷，木格栅后是挑高门厅和夹层。",
    note: "地球与街牌按现场照片定位，铭牌按作品信息复原。室内参考2014年指南，层高和楼梯位置为估算。Denning原咖啡厅现为学习空间。",
    images: [
      ["saw-exterior", "Saw Swee Hock折面立面"],
      ["saw-sheffield-entrance", "Sheffield Street入口"],
      ["saw-brick", "透空砖屏细节"],
      ["saw-upper-spiral-interior", "五至六层螺旋梯"],
      ["saw-sixth-arrival-interior", "六层梯孔与到达平台"],
      ["saw-public-interior", "公共楼层与主楼梯"],
      ["saw-globe", "The World Turned Upside Down"],
      ["saw-artwork-tablet", "地球铭牌"],
      ["sheffield-street", "Sheffield Street"],
      ["sheffield-clay-setts", "Sheffield Street树池旁红砖铺面"],
      ["sheffield-shop-frontage", "Sheffield Street店前红砖与约克石步道"],
      ["saw-first-second-interior", "1至2层楼梯"],
      ["saw-second-third-interior", "2至3层楼梯"],
      ["saw-third-fourth-interior", "3至4层楼梯"],
      ["saw-fourth-fifth-interior", "4至5层楼梯"],
      ["saw-desert-glass-interior", "Desert Room三联彩色玻璃"]
    ],
  },
  CBG: {
    streetView: {name: "cbg-square-upper-glazing-shades", label: "遮阳板"},
    primaryInteriorImage: "cbg-academic-route-interior",
    description:
      "Centre Building的红橙色遮阳板沿玻璃幕墙错落排布。广场一侧，白色交叉支撑下的红色雨棚通向两扇旋转门，两旁各有一扇平开门。",
    note: "入口和屋顶露台参考建筑图纸与实景照片。门体尺寸、门厅陈设和露台局部尺度为估算。",
    images: [["cbg-academic-route-interior", "CBG公共学术梯"], ["cbg-level1-structure-interior", "CBG一层楼板与连桥"], ["cbg-b102-auditorium-arrival-interior", "CBG.B1.02礼堂与舞台"], ["cbg-b102-auditorium-stage-interior", "CBG.B1.02礼堂的穿孔木墙与座席"], ["cbg-exterior", "Centre Building遮阳构件"],
      ["cbg-square-entrance", "Centre Building广场入口"], ["cbg-revolving-doors", "玻璃旋转门与红色雨棚"], ["cbg-square-registration", "广场侧玻璃与红橙遮阳"], ["cbg-square-upper-glazing-shades", "塔楼上部错列双层窗与红橙遮阳"], ["cbg-square-upper-stair-glazing", "楼梯玻璃近景"], ["cbg-square-red-stair-ceilings", "广场侧楼梯红色吊顶"],
      ["cbg-level2-terrace", "二层露台"], ["cbg-level6-roof-garden", "Centre Building六层屋顶花园"], ["lse-square-paving", "LSE Square石材铺装与CBG入口"], ["grange-court-cbg", "Grange Court石板步道与铁栏"], ["cbg-east-underpass", "Centre Building东侧架空通道"], ["clements-inn-upper-crossing", "Clement’s Inn上平台连接"], ["clements-inn-lower-approach", "Clement’s Inn下层步道与直梯入口"], ["campus-stc-junction-top", "St Clement’s Lane交界铺装"], ["campus-square-stone-joints", "LSE Square石材树池"],
      ["cbg-square-braced-glazing", "Centre Building广场侧X撑与三列玻璃"]
    ],
  },
  LRB: {
    description:
      "从John Watkins广场沿缓坡走向图书馆，左侧橱窗标着Library Gallery，右侧砖墙的窗台上有一排花。馆内螺旋坡道和玻璃电梯通向上层。",
    note: "入口参照2026年9月发布的照片和AccessAble实地记录。橱窗图案为示意，坡度和门斗进深按照片估算。",
    images: [
      ["lrb-watkins-front", "图书馆正门"],
      ["lrb-gallery-window", "图书馆展厅橱窗"],
      ["lrb-watkins-entrance", "广场缓坡与玻璃门"],
      ["plaza-cafe-watkins-entrance", "Plaza Café黑框玻璃和凹入门口"],
      ["plaza-cafe-step-free-threshold", "Plaza Café门槛与广场石板"],
      ["plaza-cafe-window-seating-interior", "Plaza Café木椅、窗边长凳和落地玻璃"],
      ["plaza-cafe-service-counter-interior", "Plaza Café浅色吧台与陈列柜"],
      ["lrb-exterior", "图书馆广场侧窗格与石带"],
      ["lrb-plaza-cafe", "Plaza Café玻璃亭"],
      ["lrb-portugal-street", "葡萄牙街三联窗与阁楼窗"],
      ["lrb-carey-street", "Carey Street拱窗与凸窗"],
      ["carey-telephone-kiosks", "Carey Street红色电话亭与石板人行道"],
      ["lrb-corner-entrance", "图书馆圆角入口"],
      ["lrb-roof", "分层屋顶与北向采光顶"],
      ["lrb-interior", "图书馆螺旋坡道与电梯"],
      ["lrb-services-interior", "图书馆G层公共服务区"],
      ["lrb-womens-reading-room-interior", "Carey Street拱窗与实木阅览桌"],
      ["lrb-womens-reading-entry-interior", "金字门楣与玻璃入口"],
      ["lrb-ramp-gallery-interior", "图书馆坡道与楼层连接"],
      ["lrb-blue-booth-detail-interior", "隔音卡座与转角书桌"],
      ["watkins-plaza", "John Watkins Plaza斜铺花岗岩、木桌与树池"],
      ["lrb-life-reception-workspace", "LSE LIFE弧形接待台与学习区"],
      ["grange-court-library-walk", "Grange Court图书馆北侧步道"],
      ["lincoln-square-carey-corner", "Lincoln Square沿Carey Street街角"],
    ],
  },
  CKK: {
    description:
      "从Lincoln’s Inn Fields经过银色路桩，两侧是花池和石凳。门廊上方的13块拱石围着半圆形采光窗，双排老虎窗嵌在深色坡顶。",
    note: "K54首层餐厅依据2026年校方开业实拍建模，家具摆位和室内尺度为照片估算。",
    images: [["ckk-exterior", "Cheng Kin Ku正立面与坡屋顶"], ["ckk-entrance", "中央拱形采光窗与柱式门厅"], ["ckk-forecourt", "CKK前庭"], ["ckk-stone-arch", "窗顶平拱与门廊石饰"], ["ckk-roof-pavilion", "玻璃会议亭与遮阳露台"], ["ckk-roof-terrace", "八楼露台石板与白色座椅"], ["ckk-space-house", "Kingsway对街的Space House"], ["ckk-space-house-bridge", "圆塔支柱与双层玻璃连桥"], ["ckk-interior", "Cheng Kin Ku公共中庭"], ["ckk-sounding-board-interior", "公共中庭木墙与双层廊桥"], ["ckk-115-rear-windows-interior", "CKK.1.15排式座位与转角窗"],
      ["ckk-110-teaching-interior", "CKK.1.10十八席U形桌与教学端"],
      ["ckk-110-seating-interior", "CKK.1.10来源椅位、两窗湾与完整天花"],
      ["ckk-lg08-theatre-interior", "Sheikh Zayed Theatre座席与舞台"],
      ["ckk-lg08-stage-interior", "Sheikh Zayed Theatre舞台与投影"],
      ["ckk-k54-counter-interior", "深色格栅与玻璃展柜"],
      ["ckk-k54-window-interior", "沿街玻璃与用餐座席"],
      ["lincoln-crossing-approaches", "林肯公园南侧过街铺面与警示灯"]
    ],
  },
  OLD: {
    streetView: {
      name: "old-houghton-entrance", label: "正门",
      // Look diagonally past the rail, keeping both plaques and the
      // red lobby screen visible below the overhead link on tall phones.
      portrait: {position: [-.8304, 1.78, 102.6778], target: [-7.7989, 3.97, 89.8119], fov: 36},
    },
    entranceImage: "old-clare-market",
    description:
      "Houghton Street主入口的石拱上方刻着校徽，玻璃门上方是Recycle Group的《Final Sale》。从Clare Market的红白立体校标旁走上五级台阶，就到学生服务中心。花池后还有一条坡道。",
    note: "主拱与校徽参考2026年9月的入口照片，装置参考同年3月的近照。窗格依据南立面图，花箱与展框配色按照片估计。",
    images: [
      ["old-houghton-entrance", "Houghton Street正门与蓝钢窗"], ["old-relief", "拱内的Final Sale装置"],
      ["old-heraldry", "入口石雕校徽"], ["old-clare-market", "Clare Market蓝窗与入口"],
      ["old-exterior", "Old Building外观"], ["old-roof", "Old Building屋顶与采光顶"],
      ["old-houghton-bays", "Houghton Street沿街窗带"], ["old-houghton-planters", "蓝钢窗与垂叶花箱"], ["old-houghton-notices", "坡道旁的迎新展框"],
      ["old-houghton-stone-reveal", "拱窗石材收口与金属边框"], ["old-houghton-glazing", "Houghton Street窗框与内收玻璃"], ["old-houghton-signs", "主入口两侧楼名字牌"], ["old-portal-grille", "门上双横格栅"], ["old-approach", "四级石阶、斜切石边和入口铺面"], ["old-side-approach", "坡道扶手与通风格栅"], ["old-entablature", "Houghton Street檐口与阁楼窗"], ["old-clare-market-granite", "Clare Market花岗岩铺装"], ["old-clare-doors", "学生服务中心侧门与防滑板"], ["old-interior", "OLD.4.10阶梯教室，三组座席与教学墙"], ["old-606-teaching-wall-interior", "OLD.6.06教学墙与悬挂投影"], ["old-126-seating-interior", "OLD.1.26小组座位与木饰面窗湾"],
      ["old-clare-approach", "Old Building立体校标"], ["old-clare-ramp", "Clare Market花池与坡道"],
      ["old-clare-sign", "Clare Market立体校标与花池"],
      ["old-ssc-glass-entry", "Student Services Centre磨砂标志与银色门杆"],
      ["old-clare-market-return", "Clare Market转角拱窗与石材"],
      ["old-vera-anstey", "Vera Anstey Room与U形会议桌"], ["old-vera-screen-wall", "窗边木墙及2025年更新的显示屏"],
      ["old-ffr-servery-interior", "四层餐厅取餐区"],
      ["old-ffr-salad-counter", "弧形沙拉台与玻璃罩"],
      ["old-127-seating-interior", "OLD.1.27小组座位与木饰面窗湾"]
    ],
  },
  SAL: {
    description:
      "Sir Arthur Lewis Building的北立面面向Lincoln’s Inn Fields。两座角塔之间是双层卷曲山墙。侧巷的玻璃门通向接待台、闸机和公共走廊。",
    note: "立面主要尺度依据照片估计，未见背面仍简化。",
    images: [["sal-interior", "公共走廊与楼梯"], ["sal-lg-stairs-interior", "LG公共主梯"], ["sal-g-corridor-interior", "G公共环廊"], ["sal-connected-entry-interior", "入口亭与公共通廊"], ["sal-exterior", "Sir Arthur Lewis Building沿街立面"], ["sal-north-frontage", "北立面红砖与铅皮落水管"], ["sal-central-gable", "中央山墙、凸窗与石雕纹章"], ["sal-tower-roofs", "塔楼屋顶"], ["sal-oriels", "凸窗侧窗与蓝色窗框"], ["sal-public-entrance", "玻璃入口亭与公共接待"], ["sal-entrance-exterior", "公共入口与历史立面"], ["sal-b01-seating-interior", "SAL.B.01二十席与入口窗湾"]],
  },
  CLM: {
    entranceImage: "clm-inscription",
    description:
      "面向Aldwych的凸弧石材立面带跨层高窗和窄阳台。柱廊下的双扇木门经短坡连接玻璃内门，上方是带老虎窗的阁楼屋顶。",
    note: "外木门净宽1.53米，玻璃内门净宽1.45米。入口坡面与门框细节依据踏勘照片估算。",
    images: [
      ["strand-st-clement-danes-garden", "Strand花园弧形石座与种植"],
      ["strand-st-clement-danes-approach", "St Clement Danes花园与保留步道"],["clm-exterior", "Clement House曲面立面与临街护栏"], ["clm-aldwych-entrance", "Aldwych入口木门、坡道与玻璃门"], ["clement-aldwych-footway", "Clement House临Aldwych步道"], ["clm-capitals", "入口柱头卷饰"], ["clm-inscription", "弧形檐带与校名题字"], ["clm-interior", "CLM.1.01小组教室，四组三角桌与木墙裙"], ["clm-402-teaching-wall-interior", "白板、木门与纵向过道"], ["clm-402-seating-interior", "120席、六排双人桌与侧墙百叶"], ["clm-g03-seating-interior", "CLM.G.03环绕座位与窗湾"], ["clm-102-seating-interior", "CLM.1.02五组六人桌与古典木墙"],
      ["bush-house-aldwych-frontage", "Bush House中央门廊与Aldwych人行道"],
      ["bush-house-aldwych-wings", "Bush House两翼、柱廊与街道"],
      ["portugal-serle-roadway", "Portugal Street与Serle Street转角铺面"]
    ],
  },
  KSW: {
    description:
      "20 Kingsway的红砖立面中央有一座凸窗。下方是浅色石门廊，蓝色灯架和红色校徽在左侧，两级踏步直抵木门。",
    note: "门扇角度和门厅进深按照片估算，屋顶和背面已简化。",
    images: [["ksw-exterior", "20 Kingsway完整主立面"], ["ksw-212-teaching-wall-interior", "KSW.2.12双屏教学墙"], ["ksw-102-seating-interior", "KSW.1.02两排写字板椅与侧窗"], ["ksw-202-teaching-wall-interior", "KSW.2.02白板、投影和研讨座席"], ["remnant-crossing", "Remnant Street落坡路缘与过街白点"]],
  },
  OCS: {
    description:
      "低矮的Old Curiosity Shop藏在现代建筑之间。不对称瓦屋顶、深绿木店面与墙面题字保留其鲜明尺度。",
    note: "2026年实拍确认深色玻璃和青绿色展板。屋顶和木框依据修复后照片，展板小字未转录。",
    images: [
      ["ocs-exterior", "Old Curiosity Shop街景"],
      ["ocs-entrance", "沿街展窗与石板路"],
      ["ocs-roof", "瓦屋顶与木框门窗"],
    ],
  },
  PAN: {
    description:
      "主入口上方的五扇宽窗与预制板竖缝对齐。楼下的双旋转门通往两座塔楼。",
    note: "13层沿用地图记录，楼高约44米。窗后布置按照片估计。",
    images: [
      ["pan-faw-exterior", "Pankhurst House外观"],
      ["pan-faw-entrance", "双旋转门与镂空门楣"],
      ["pan-office-windows", "入口上方的五联窗"],
      ["pan-return", "首层转角玻璃与窗框"],
      ["clements-inn-apron", "Clement’s Inn沥青前坪"],
      ["clements-inn-lower-walk", "Clement’s Inn低位步道与单车架"],
      ["pan-201-teaching-wall-interior", "PAN.2.01教学墙与协作座位"],
    ],
  },
  FAW: {
    description:
      "横向长窗沿外墙折向转角。靠近Clement’s Inn的窗下露出浅灰色预制板，细金属窗框后可见深浅不一的百叶帘。",
    note: "层高和窗后布置为估计。",
    images: [
      ["fawcett-south-roof-and-ribbon", "南侧窗带与屋顶服务平台"],
      ["fawcett-north-roof-line", "北侧屋脊与屋面机房"],
      ["faw-exterior", "Fawcett House外观"],
      ["faw-folded-windows", "转角窗带与百叶帘"],
      ["pan-faw-entrance", "共用入口细节"],
      ["faw-102-seating-interior", "FAW.1.02四组六人桌与木饰面隔断"],
      ["faw-103-seating-interior", "FAW.1.03小组座位与斜边窗带"]
    ],
  },
};

export function detailFor(building) {
  const existing = buildingDetails[building.code];
  if (existing) {
    let exteriorImages = building.closeupImage && !existing.images.some(([name]) => name === building.closeupImage)
      ? [...existing.images, [building.closeupImage, `${building.name}${building.detailView.label}`]] : existing.images;
    const allImages = [...exteriorImages, ...(building.interiorSpaces || []).map(space => [space.gallery, space.label])];
    // A camera shortcut and a room can refer to the same canonical image.
    exteriorImages = [...new Map(allImages.map(image => [image[0], image])).values()];
    if (!building.interiorStudy) return { ...existing, images: exteriorImages };
    const imageName = existing.primaryInteriorImage ?? `${building.code.toLowerCase()}-interior`;
    const images = exteriorImages.some(([name]) => name === imageName)
      ? exteriorImages : [...exteriorImages, [imageName, building.interiorStudy.label]];
    const note = existing.note.replace(/未建立内部|未建内部/g, "未建立完整内部");
    return { ...existing, images, note: `${note}${building.interiorStudy.scope}` };
  }
  const descriptions = {
    unlocated:
      "已建立楼宇资料条目，尚未确认独立建筑轮廓，地图中不虚构位置或形体。",
    provisional:
      "建筑身份已确认，模型占地边界及与相邻建筑的衔接仍待校准。",
    construction: "当前保留施工地块，不将未来方案效果图作为已经建成的建筑。",
    massing:
      "已按地图轮廓建立简化建筑体量。立面节奏和高度为估计，细节将继续完善。",
  };
  return {
    description: descriptions[building.status],
    note: "本页用于建筑形态展示，不作为实际位置、通行条件或室内布局的精确依据。",
    images: [],
  };
}
