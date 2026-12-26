{
  config,
  lib,
  ...
}:

let
  cfg = config.modules.wifi;

  # All shared networks - single source of truth
  sharedNetworks = {
    # Home networks
    "5G_Vuon Nha" = {
      pskRaw = "ext:vuonnha";
    };
    "VINA_NHA MINH 1" = {
      pskRaw = "ext:nhaminh";
    };
    "VINA_NHA MINH" = {
      pskRaw = "ext:nhaminh";
    };

    # Cafes and restaurants
    "La Preso 5.0Ghz" = {
      pskRaw = "ext:lapreso";
    };
    "MSTT_5G" = {
      pskRaw = "ext:mstt";
    };
    "MSTT_5G_Plus_5G" = {
      pskRaw = "ext:mstt";
    };
    "Mai Trang" = {
      pskRaw = "ext:maitrang";
    };
    "Kashew Deli" = {
      pskRaw = "ext:kashew";
    };
    "DoveZi Coffee" = {
      pskRaw = "ext:dovezi";
    };
    "CAFE_KOHI_5Ghz" = {
      pskRaw = "ext:kohitayninh";
    };
    "Tra Sua L'Latino 5 5Ghz" = {
      pskRaw = "ext:llatino";
    };
    "5 SENSES_vina" = {
      pskRaw = "ext:5senses";
    };
    "Home Coffee 01" = {
      pskRaw = "ext:homecoffee";
    };
    "YAMA_5G" = {
      pskRaw = "ext:yama";
    };
    "YAMA 1" = {
      pskRaw = "ext:yama";
    };
    "Ngot.Cafe" = {
      pskRaw = "ext:ngotcafe";
    };
    "LyLy Coffee" = {
      pskRaw = "ext:lyly";
    };
    "Sales Bua" = {
      pskRaw = "ext:salesbua";
    };
    "Le Montage Bar & Bistro" = {
      pskRaw = "ext:lemontage";
    };
    "TomatoBookKafe New" = {
      pskRaw = "ext:tomato";
    };
    "1273" = {
      pskRaw = "ext:nhalan";
    };
    "ROOM NHA NOI" = {
      pskRaw = "ext:roomnhanoi";
    };
    "Homestay in Tay Ninh" = {
      pskRaw = "ext:homestaytayninh";
    };
    "Hem ca phe 5g" = {
      pskRaw = "ext:cafehem";
    };
    "The Coffee Bean & Tea Leaf" = {
      pskRaw = "ext:coffeebean";
    };
    "Giong Cafe" = {
      pskRaw = "ext:giongcafe";
    };
    "Green Cafe" = {
      pskRaw = "ext:greencafe";
    };
    "KAI Coffee" = {
      pskRaw = "ext:kaicoffee";
    };
    "G1910 SSR" = {
      pskRaw = "ext:g1910";
    };
    "Sinh-x" = {
      pskRaw = "ext:sinhiphone";
    };
    "KIM SON" = {
      pskRaw = "ext:kimson";
    };
    "A MERCI" = {
      pskRaw = "ext:amercy";
    };
    "The Risu_5G" = {
      pskRaw = "ext:risu";
    };
    "The Coffee House" = {
      pskRaw = "ext:coffeehouseTN";
    };
    "CAFE TAM 3" = {
      pskRaw = "ext:cafetam";
    };
    "THE MOON" = {
      pskRaw = "ext:themoon";
    };
    "Adiuvat Coffee Roasters" = {
      pskRaw = "ext:nhadiu";
    };
    "ADIUVAT Coffee Roasters" = {
      pskRaw = "ext:adiuvat";
    };
    "TheLaiKafe" = {
      pskRaw = "ext:laikafe";
    };
    "Grandma Lu's" = {
      pskRaw = "ext:grandmalu";
    };
    "LAZANIA" = {
      pskRaw = "ext:lazania";
    };
    "80+ COFFEE ROASTERY" = {
      pskRaw = "ext:hcm80plus";
    };
    "BHouse 2" = {
      pskRaw = "ext:bhouse";
    };
    "LOTUS 18 NPK L4" = {
      pskRaw = "ext:lotusnpk";
    };
    "LOTUS 18 NPK  L3" = {
      pskRaw = "ext:lotusnpk";
    };
    "Happy House" = {
      pskRaw = "ext:sg_vin_hh";
    };
    "GRIN_cafenstay" = {
      pskRaw = "ext:quinhon_grin";
    };
    "Nhoan L1" = {
      pskRaw = "ext:hcm_nhoan";
    };
    "Holo Fairy House" = {
      pskRaw = "ext:holoHanoi";
    };
    "K&T_Coffee" = {
      pskRaw = "ext:ktcoffee";
    };
    "CatAnhCoffee5G" = {
      pskRaw = "ext:sg_2_catanh";
    };
    "HWS_Member" = {
      pskRaw = "ext:sg_helloword";
    };
    "Hestia cafe" = {
      pskRaw = "ext:qn_hestia";
    };
    "tree hugger" = {
      pskRaw = "ext:qn_treehugger";
    };
    "vuon chan 16" = {
      pskRaw = "ext:qn_chantea";
    };
    "BINH MINH homestay_5G" = {
      pskRaw = "ext:nh_binhminh";
    };
    "JOY HomeL2-5G" = {
      pskRaw = "ext:sg_joyhome";
    };
    "Mango Tree" = {
      pskRaw = "ext:qn_mangotree";
    };
    "BaiDinhHotel-R125" = {
      pskRaw = "ext:hn_baidinh_hotel";
    };
    "Bar Coffee" = {
      pskRaw = "ext:hn_baidinh_hotel";
    };
    "LPH House 5G" = {
      pskRaw = "ext:hn_lphhouse";
    };
    "TENEMENT ZONE 1 5G" = {
      pskRaw = "ext:hn_tenement";
    };
    "Hoianese Old Town f4b" = {
      pskRaw = "ext:dn_hoianese";
    };
    "IKIGAI" = {
      pskRaw = "ext:dn_ikigai";
    };
    "TRA Coffee & Tea House 5GHz" = {
      pskRaw = "ext:dn_trateahouse";
    };
    "Seahorse Han Market by Haviland" = {
      pskRaw = "ext:dn_joycafe";
    };
    "The Interlude" = {
      pskRaw = "ext:dn_interlude";
    };
    "LAROSE COFFEE" = {
      pskRaw = "ext:qn_larose_1";
    };
    "Larose Coffee" = {
      pskRaw = "ext:qn_larose";
    };
    "Tiem Banh Doan Gia" = {
      pskRaw = "ext:kh_doangia";
    };
    "CENTRE HOTEL" = {
      pskRaw = "ext:dn_centre";
    };
    "KIEU GIANG" = {
      pskRaw = "ext:kh_nhaan";
    };
    "NHIEN coffee" = {
      pskRaw = "ext:kh_nhiencafe";
    };
    "S&D Suites 5F" = {
      pskRaw = "ext:sg_120_dongvancong";
    };
    "Adiuvat Home" = {
      pskRaw = "ext:nhadiu";
    };
    "Coffee Ngoc Nhi" = {
      pskRaw = "ext:sg_cafeemc";
    };
    "Ca Re CaFe 5G" = {
      pskRaw = "ext:sg_carecafe";
    };
    "The Yen Coffee and Tea" = {
      pskRaw = "ext:tuyhoa_yencoffeetea";
    };
    "Sport Coffee" = {
      pskRaw = "ext:sg_sportcafe";
    };
    "Nha Minh" = {
      pskRaw = "ext:kh_nhaminh";
    };
    "CA PHE BAO NGUYEN" = {
      pskRaw = "ext:kh_baonguyen";
    };
    "KiKu Cafe Bar" = {
      pskRaw = "ext:kh_kikubar";
    };
    "LA VIETTEL" = {
      pskRaw = "ext:dn_lascafe";
    };
    "ChuoiKSvenbiengiatot" = {
      pskRaw = "ext:dn_kissgroup";
    };
    "NGHE CAFFE STAGE 2_5G" = {
      pskRaw = "ext:qn_nghecafe";
    };
    "L4 404,405" = {
      pskRaw = "ext:sg_loftlau4";
    };
    "GEEK Hub" = {
      pskRaw = "ext:sg_geekhubndc";
    };
    "Hello Mia" = {
      pskRaw = "ext:sg_hellomia";
    };
    "DELION CAFE" = {
      pskRaw = "ext:kh_delionvangia";
    };
    "TOLI COFFEE" = {
      pskRaw = "ext:kh_bellacafe";
    };
    "Skyler Nest Wifi" = {
      pskRaw = "ext:sg_skylernest";
    };
    "Every Half Coffee Roasters" = {
      pskRaw = "ext:sg_everyhalf_bt";
    };
    "Latica Coffee" = {
      pskRaw = "ext:sg_latica";
    };
    "The Wiselands Coffee" = {
      pskRaw = "ext:sg_wiseland";
    };
    "Mon Mon Ext" = {
      pskRaw = "ext:nt_monmon";
    };
    "Min Home" = {
      pskRaw = "ext:bmt_minhome";
    };
    "1993 Tea&Coffee" = {
      pskRaw = "ext:kh_1993coffeenh";
    };
    "Hien Coffee" = {
      pskRaw = "ext:kh_hiencoffeenh";
    };
    "BELLA CAFE 1" = {
      pskRaw = "ext:kh_bellacafe";
    };
    "BELLA CAFE 3" = {
      pskRaw = "ext:kh_bellacafe";
    };
    "FOXHOUSE PICK BREW" = {
    };
    "TRAM COFFEE & MORE" = {
      pskRaw = "ext:th_tramcoffee";
    };
    "YuuCoffee Tret" = {
      pskRaw = "ext:hcm_yuucoffeeq7";
    };
    "Hustle Viet Nam" = {
      pskRaw = "ext:hcm_hustle_q7";
    };
    "WORKFLOW_MBS" = {
      pskRaw = "ext:hcm_workflow_q7";
    };
    "Ohara-Coffee" = {
      pskRaw = "ext:hcm_ohara_q7";
    };
    "FPT lazania" = {
      pskRaw = "ext:tn_lazania_datthanh";
    };
    "Soi Vot Xua Inside" = {
      pskRaw = "ext:tn_soivotxua";
    };
    "Cuu Long Ca Phe" = {
      pskRaw = "ext:hcm_cuulongcaphe_q1";
    };
    "LUNA COFFEE" = {
      pskRaw = "ext:kh_luna_nh";
    };
    "PTCOM_L3" = {
      pskRaw = "ext:hcm_airbnb_q7_ptcom";
    };
    "Lena Den 5G" = {
      pskRaw = "ext:hcm_lena";
    };
    "NergyLand Coffee 5G" = {
      pskRaw = "ext:kh_vg_nergy";
    };
    "ca phe here" = {
      pskRaw = "ext:kh_here";
    };
    "Nora Roastery Coffee" = {
      pskRaw = "ext:kh_nora";
    };
    "Kcafe" = {
      pskRaw = "ext:kh_kcafe";
    };
    "Thuc CAFE 5G" = {
      pskRaw = "ext:kh_thuc";
    };
    "Full House T4.1" = {
      pskRaw = "ext:kh_fullhouse";
    };
    "Alam Roastery" = {
      pskRaw = "ext:kh_alam";
    };
    "Bao ngoc 3" = {
      pskRaw = "ext:hcm_baongoc_q7";
    };
    "Faro Cafe 5G" = {
      pskRaw = "ext:hcm_faro";
    };
    "Kim Son" = {
      pskRaw = "ext:qn_nhanoi";
    };

    # Open networks (no password)
    "TOCEPO" = { };
    "JollyTea" = { };
    "Pax Ana Resort" = { };
    "Starbucks" = { };
    "WORKFLOW CAFE" = { };
    "Hotel du Parc Hanoi" = { };
    "Hust_C1_213" = { };
    "@ TASECO FREE WIFI" = { };
    "Highlands Coffee" = { };
    "AMERICANO" = { };
  };
in
{
  options.modules.wifi = {
    enable = lib.mkEnableOption "Shared WiFi configuration using SOPS secrets";

    extraNetworks = lib.mkOption {
      type = lib.types.attrs;
      default = { };
      description = "Additional per-host networks to merge with shared networks";
    };

    userControlled = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = "Allow user control via wpa_cli";
    };

    interfaces = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ ];
      description = "Wireless interfaces to use (e.g. [ \"wlp9s0\" ]). Empty list uses auto-detection.";
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = config.modules.sops.enable;
        message = "modules.wifi requires modules.sops.enable = true for SOPS-encrypted WiFi credentials";
      }
    ];

    networking.wireless = {
      enable = true;
      secretsFile = config.sops.secrets."wifi/credentials".path;
      inherit (cfg) userControlled;
      networks = sharedNetworks // cfg.extraNetworks;
    }
    // lib.optionalAttrs (cfg.interfaces != [ ]) { inherit (cfg) interfaces; };
  };
}
